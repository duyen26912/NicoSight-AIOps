"""Prometheus, Jaeger, K8s API (pods/log, previous=true) qua SA rca-reader.

- metrics: Prometheus range query trên recording rule golden signals
  (`infra/manifests/monitoring/rules-golden-signals.yaml`).
- topology: `traces_service_graph_request_total` (+ `_failed_total`) trong cửa sổ.
- logs: K8s API `pods/log`, kèm log container trước restart (previous=true).
- traces: Jaeger query API v3 (OTLP JSON; Jaeger v2 đã bỏ /api/traces cũ).

Chỉ đọc. Prometheus/Jaeger không có auth trong cluster; mọi lời gọi K8s API đi
qua danh tính rca-reader (`services/k8s.reader_client`).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import httpx

from src.config import Settings, get_settings
from src.datasources.base import (
    EdgeSample,
    LogLine,
    MetricSeries,
    Sample,
    TimeWindow,
    TraceSummary,
)

logger = logging.getLogger("itops.datasources.live")

# signal chuẩn → recording rule. Cột `service` có sẵn trong các rule này.
GOLDEN_SIGNAL_QUERIES: dict[str, str] = {
    "request_rate": "aiops:service_request_rate:1m",
    "error_ratio": "aiops:service_error_ratio:1m",
    "latency_p99_seconds": "aiops:service_latency_p99_seconds:2m",
}

_EDGE_REQ = "sum by (client, server) (increase(traces_service_graph_request_total[{r}]))"
_EDGE_FAIL = "sum by (client, server) (increase(traces_service_graph_request_failed_total[{r}]))"

# Prometheus giới hạn 11 000 điểm mỗi series.
_MAX_POINTS = 10_000


class DataSourceError(RuntimeError):
    pass


def _ts(dt: datetime) -> float:
    return dt.timestamp()


def _step_for(window: TimeWindow) -> int:
    """Bước lấy mẫu: 15s (bằng scrape interval), nới ra khi cửa sổ dài."""
    secs = window.duration.total_seconds()
    return max(15, int(secs // _MAX_POINTS) + 1)


def _prom_range(seconds: float) -> str:
    return f"{max(int(seconds), 60)}s"


def _promql_service_filter(services: list[str] | None) -> str:
    if not services:
        return ""
    return '{service=~"' + "|".join(s.replace('"', "") for s in services) + '"}'


class LiveDataSource:
    """DataSource trên cluster k3s thật."""

    name = "live"

    def __init__(
        self,
        settings: Settings | None = None,
        http: httpx.Client | None = None,
        core_v1=None,
        now=None,
    ):
        self.settings = settings or get_settings()
        self._http = http or httpx.Client(timeout=self.settings.http_timeout_seconds)
        self._core_v1 = core_v1  # None = dựng lười từ rca-reader khi cần
        self._now = now or (lambda: datetime.now(UTC))

    # ---------------- window ----------------
    def window(self) -> TimeWindow:
        return TimeWindow.last(timedelta(minutes=self.settings.live_window_minutes), self._now())

    # ---------------- Prometheus ----------------
    def _prom(self, path: str, params: dict) -> list[dict]:
        url = self.settings.prometheus_url.rstrip("/") + path
        try:
            r = self._http.get(url, params=params)
            r.raise_for_status()
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise DataSourceError(f"Prometheus {path} lỗi: {e}") from e
        if body.get("status") != "success":
            raise DataSourceError(f"Prometheus trả lỗi: {body.get('error', body)}")
        return body["data"]["result"]

    def query_range(self, promql: str, window: TimeWindow, step: int | None = None) -> list[dict]:
        return self._prom(
            "/api/v1/query_range",
            {"query": promql, "start": _ts(window.start), "end": _ts(window.end), "step": step or _step_for(window)},
        )

    def query(self, promql: str, at: datetime) -> list[dict]:
        return self._prom("/api/v1/query", {"query": promql, "time": _ts(at)})

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        out: list[MetricSeries] = []
        flt = _promql_service_filter(services)
        step = _step_for(window)
        for signal, rule in GOLDEN_SIGNAL_QUERIES.items():
            for r in self.query_range(rule + flt, window, step):
                svc = r["metric"].get("service")
                if not svc:
                    continue
                samples = [
                    Sample(datetime.fromtimestamp(float(t), UTC), float(v))
                    for t, v in r.get("values", [])
                    if v not in ("NaN", "+Inf", "-Inf")
                ]
                out.append(MetricSeries(service=svc, signal=signal, samples=samples))
        return out

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        rng = _prom_range(window.duration.total_seconds())
        req = self.query(_EDGE_REQ.format(r=rng), window.end)
        fail = {(r["metric"].get("client"), r["metric"].get("server")): float(r["value"][1])
                for r in self.query(_EDGE_FAIL.format(r=rng), window.end)}
        edges: list[EdgeSample] = []
        for r in req:
            c, s = r["metric"].get("client"), r["metric"].get("server")
            if not c or not s:
                continue
            edges.append(EdgeSample(client=c, server=s, requests=float(r["value"][1]), failed=fail.get((c, s), 0.0)))
        return edges

    # ---------------- K8s logs (rca-reader) ----------------
    def _core(self):
        if self._core_v1 is None:
            from src.services.k8s import core_v1

            self._core_v1 = core_v1()
        return self._core_v1

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        ns = self.settings.boutique_namespace
        core = self._core()
        pods = core.list_namespaced_pod(ns, label_selector=f"app={service}").items
        since = max(1, int((self._now() - window.start).total_seconds()))
        out: list[LogLine] = []
        for pod in pods:
            name = pod.metadata.name
            restarted = any((cs.restart_count or 0) > 0 for cs in (pod.status.container_statuses or []))
            variants = [(False, {"since_seconds": since})]
            if restarted:
                variants.append((True, {}))  # log trước restart không lọc theo thời gian
            for previous, extra in variants:
                try:
                    text = core.read_namespaced_pod_log(
                        name, ns, tail_lines=limit, previous=previous, timestamps=True, **extra
                    )
                except Exception as e:  # pod mới chưa có container trước, container khác tên...
                    logger.debug("Bỏ qua log %s previous=%s: %s", name, previous, e)
                    continue
                out.extend(LogLine(service, name, ln, previous) for ln in (text or "").splitlines() if ln.strip())
        return out[-limit * 2 :]

    # ---------------- Jaeger (API v3, OTLP JSON) ----------------
    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        # Jaeger v2 đã bỏ /api/traces cũ; /api/v3 trả OTLP JSON.
        url = self.settings.jaeger_url.rstrip("/") + "/api/v3/traces"
        params = {
            "query.service_name": service,
            "query.start_time_min": _rfc3339(window.start),
            "query.start_time_max": _rfc3339(window.end),
            "query.num_traces": limit,
        }
        try:
            r = self._http.get(url, params=params)
            if r.status_code == 404:  # không có trace nào khớp
                return []
            r.raise_for_status()
            resource_spans = (r.json().get("result") or {}).get("resourceSpans") or []
        except (httpx.HTTPError, ValueError) as e:
            raise DataSourceError(f"Jaeger lỗi: {e}") from e
        return summarize_otlp_traces(resource_spans, service)[:limit]


def _rfc3339(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _service_name(resource: dict) -> str | None:
    for a in resource.get("attributes") or []:
        if a.get("key") == "service.name":
            return (a.get("value") or {}).get("stringValue")
    return None


def _is_error(span: dict) -> bool:
    return (span.get("status") or {}).get("code") in (2, "2", "STATUS_CODE_ERROR")


def summarize_otlp_traces(resource_spans: list[dict], service: str) -> list[TraceSummary]:
    """Gom span của `service` theo traceId; mỗi trace một dòng tóm tắt (span sớm nhất)."""
    by_trace: dict[str, list[dict]] = {}
    for rs in resource_spans:
        if _service_name(rs.get("resource") or {}) != service:
            continue
        for ss in rs.get("scopeSpans") or []:
            for sp in ss.get("spans") or []:
                by_trace.setdefault(sp.get("traceId", ""), []).append(sp)
    out: list[TraceSummary] = []
    for trace_id, spans in by_trace.items():
        root = min(spans, key=lambda s: int(s.get("startTimeUnixNano", 0)))
        start_ns, end_ns = int(root.get("startTimeUnixNano", 0)), int(root.get("endTimeUnixNano", 0))
        out.append(
            TraceSummary(
                trace_id=trace_id,
                service=service,
                operation=root.get("name", ""),
                start=datetime.fromtimestamp(start_ns / 1e9, UTC),
                duration_ms=max(0, end_ns - start_ns) / 1e6,
                error=any(_is_error(s) for s in spans),
            )
        )
    return sorted(out, key=lambda t: t.start, reverse=True)
