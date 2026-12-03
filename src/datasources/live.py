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
import math
import re
from datetime import UTC, datetime, timedelta

import httpx

from src.app_profile import get_profile
from src.config import Settings, get_settings
from src.datasources.base import (
    ChangeRecord,
    EdgeSample,
    LogLine,
    MetricSeries,
    PodStatus,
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
# p99 latency của từng cạnh, đo ở span CLIENT của caller (G3-05). Độ trễ mạng tiêm vào callee không có trong span
# server của callee mà chỉ hiện ở đây; callee không tracing (cart) cũng có cạnh nhờ span client của caller.
# `{sel}`: bộ chọn nhãn — rỗng khi truy vấn mọi cạnh, `{client="a",server="b"}` cho PromQL của một cạnh (G4-23).
_EDGE_P99_T = ("histogram_quantile(0.99, sum by (client, server, le) "
               "(rate(traces_service_graph_request_client_seconds_bucket{sel}[2m])))")
_EDGE_P99 = _EDGE_P99_T.format(sel="")
EDGE_LATENCY_SIGNAL = "edge_latency_p99_seconds"
# Tốc độ lời gọi và lời gọi lỗi theo cạnh (G3-07), cùng cách đo (span client) và cùng cửa sổ rate 2m để chia được cho nhau.
_EDGE_REQ_RATE_T = "sum by (client, server) (rate(traces_service_graph_request_total{sel}[2m]))"
_EDGE_FAIL_RATE_T = "sum by (client, server) (rate(traces_service_graph_request_failed_total{sel}[2m]))"
_EDGE_REQ_RATE = _EDGE_REQ_RATE_T.format(sel="")
_EDGE_FAIL_RATE = _EDGE_FAIL_RATE_T.format(sel="")
EDGE_REQUEST_SIGNAL = "edge_request_rate"
EDGE_FAILED_SIGNAL = "edge_failed_rate"

# Tài nguyên theo pod (cAdvisor + kube-state-metrics), gom về service theo tên pod.
# Không gom theo container: tên container tuỳ app (Online Boutique: đều "server", redis-cart: "redis").
_SEL = '{namespace="{ns}",container!="",container!="POD"}'
RESOURCE_QUERIES: dict[str, str] = {
    "cpu_cores": "sum by (pod) (rate(container_cpu_usage_seconds_total" + _SEL + "[1m]))",
    "cpu_throttle_ratio": (
        "sum by (pod) (rate(container_cpu_cfs_throttled_periods_total" + _SEL + "[1m]))"
        " / sum by (pod) (rate(container_cpu_cfs_periods_total" + _SEL + "[1m]))"
    ),
    "memory_bytes": "sum by (pod) (container_memory_working_set_bytes" + _SEL + ")",
    "memory_limit_ratio": (
        "sum by (pod) (container_memory_working_set_bytes" + _SEL + ")"
        ' / sum by (pod) (kube_pod_container_resource_limits{namespace="{ns}",resource="memory"})'
    ),
    # counter tích luỹ cả đời pod: bên đọc lấy hiệu cuối − đầu cửa sổ
    "restarts": 'sum by (pod) (kube_pod_container_status_restarts_total{namespace="{ns}"})',
}

_POD_SUFFIX = re.compile(r"-[a-z0-9]{6,10}-[a-z0-9]{5}$")


def service_of_pod(pod: str) -> str:
    """paymentservice-5bfff7cddc-nd9js → paymentservice (Deployment → ReplicaSet → Pod)."""
    return _POD_SUFFIX.sub("", pod)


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


# ---------------- PromQL của MỘT chuỗi (G4-23: evidence `ref.query` → deeplink Prometheus) ----------------
# Cùng biểu thức đã chạy, chỉ thu hẹp nhãn về đúng chuỗi mà evidence nói tới, để mở trên Prometheus UI ra đúng
# đường đó thay vì mọi service / mọi cạnh.
def _lit(value: str) -> str:
    """Chuỗi PromQL trong nháy kép."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def edge_selector(client: str, server: str) -> str:
    return "{client=" + _lit(client) + ",server=" + _lit(server) + "}"


def golden_query(signal: str, service: str) -> str | None:
    rule = GOLDEN_SIGNAL_QUERIES.get(signal)
    return None if rule is None else rule + "{service=" + _lit(service) + "}"


_SAFE_SERVICE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")  # tên DNS-1123: dùng thẳng trong regex được


def resource_query(signal: str, service: str, namespace: str) -> str | None:
    """PromQL tài nguyên của một service: lọc pod của service (tên Deployment + hậu tố ReplicaSet / pod, như
    `service_of_pod`), gộp như code gộp (ratio: pod tệ nhất = max, còn lại: cộng các pod = sum)."""
    tmpl = RESOURCE_QUERIES.get(signal)
    if tmpl is None or not _SAFE_SERVICE.match(service):
        return None
    pods = f'pod=~"{service}|{service}-[a-z0-9]{{6,10}}-[a-z0-9]{{5}}"'
    inner = tmpl.replace('namespace="{ns}"', f"namespace={_lit(namespace)},{pods}")
    return f"{'max' if signal.endswith('ratio') else 'sum'}({inner})"


def _edge_of(row: dict, wanted: set[str]) -> tuple[str, str] | None:
    """(client, server) của một chuỗi service graph; None nếu thiếu nhãn, từ `user`, hoặc không chạm `wanted`."""
    c, s = row["metric"].get("client"), row["metric"].get("server")
    if not c or not s or c == "user" or (wanted and not ({c, s} & wanted)):
        return None
    return c, s


def _finite(values: list) -> list[tuple[str, float]]:
    """[(mốc, giá trị)] của các mẫu hữu hạn (bỏ NaN / ±Inf)."""
    out = []
    for t, v in values:
        x = float(v)
        if math.isfinite(x):
            out.append((t, x))
    return out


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
                out.append(MetricSeries(service=svc, signal=signal, samples=samples, query=golden_query(signal, svc)))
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

    def edge_latency(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        """p99 latency theo cạnh client → server (đo phía client). `service` = "client->server".

        Chỉ giữ cạnh có client hoặc server thuộc `services`; bỏ cạnh từ `user` (không phải service).
        """
        wanted = set(services or [])
        out: list[MetricSeries] = []
        for r in self.query_range(_EDGE_P99, window, _step_for(window)):
            edge = _edge_of(r, wanted)
            if edge is None:
                continue
            c, s = edge
            samples = [Sample(datetime.fromtimestamp(float(t), UTC), float(v))
                       for t, v in r.get("values", []) if v not in ("NaN", "+Inf", "-Inf")]
            if samples:
                out.append(MetricSeries(service=f"{c}->{s}", signal=EDGE_LATENCY_SIGNAL, samples=samples,
                                        query=_EDGE_P99_T.format(sel=edge_selector(c, s))))
        return out

    def edge_errors(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        """Lưu lượng và lời gọi lỗi theo cạnh client → server (đo phía client), mỗi cạnh một cặp series.

        Cặp gồm `edge_request_rate` rồi `edge_failed_rate` (req/s, rate 2m), cùng `service` = "client->server" và cùng
        mốc thời gian của chuỗi request: mẫu failed thiếu / NaN / cạnh chưa từng lỗi (Prometheus không có chuỗi) = 0.
        Cạnh không có mẫu request hữu hạn nào thì bỏ. Cùng bộ lọc cạnh với `edge_latency`. Đúng 2 truy vấn.
        """
        wanted = set(services or [])
        step = _step_for(window)
        requests = self.query_range(_EDGE_REQ_RATE, window, step)
        failed: dict[tuple[str, str], dict[float, float]] = {}
        for r in self.query_range(_EDGE_FAIL_RATE, window, step):
            edge = _edge_of(r, wanted)
            if edge is not None:
                failed[edge] = {float(t): v for t, v in _finite(r.get("values", []))}
        out: list[MetricSeries] = []
        for r in requests:
            edge = _edge_of(r, wanted)
            if edge is None:
                continue
            req = _finite(r.get("values", []))
            if not req:
                continue
            fail = failed.get(edge, {})
            name = f"{edge[0]}->{edge[1]}"
            sel = edge_selector(*edge)
            out.append(MetricSeries(name, EDGE_REQUEST_SIGNAL,
                                    [Sample(datetime.fromtimestamp(float(t), UTC), v) for t, v in req],
                                    query=_EDGE_REQ_RATE_T.format(sel=sel)))
            out.append(MetricSeries(name, EDGE_FAILED_SIGNAL,
                                    [Sample(datetime.fromtimestamp(float(t), UTC), fail.get(float(t), 0.0))
                                     for t, _ in req],
                                    query=_EDGE_FAIL_RATE_T.format(sel=sel)))
        return out

    def resources(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        """CPU / memory theo service (cộng các pod của service). Không có limit thì bỏ memory_limit_ratio."""
        ns = get_profile(self.settings).namespace
        step = _step_for(window)
        out: list[MetricSeries] = []
        for signal, tmpl in RESOURCE_QUERIES.items():
            per_service: dict[str, dict[datetime, float]] = {}
            for r in self.query_range(tmpl.replace("{ns}", ns), window, step):
                svc = service_of_pod(r["metric"].get("pod", ""))
                if not svc or (services and svc not in services):
                    continue
                acc = per_service.setdefault(svc, {})
                for t, v in r.get("values", []):
                    if v in ("NaN", "+Inf", "-Inf"):
                        continue
                    ts = datetime.fromtimestamp(float(t), UTC)
                    # ratio: lấy pod tệ nhất; còn lại: cộng các pod
                    acc[ts] = max(acc.get(ts, 0.0), float(v)) if signal.endswith("ratio") else acc.get(ts, 0.0) + float(v)
            for svc, points in per_service.items():
                out.append(MetricSeries(svc, signal, [Sample(ts, v) for ts, v in sorted(points.items())],
                                        query=resource_query(signal, svc, ns)))
        return out

    # ---------------- K8s (rca-reader) ----------------
    def pods(self, service: str) -> list[PodStatus]:
        """Trạng thái pod hiện tại của service: ready, restart, lý do kết thúc lần trước."""
        profile = get_profile(self.settings)
        out: list[PodStatus] = []
        for pod in self._core().list_namespaced_pod(profile.namespace, label_selector=profile.pod_selector(service)).items:
            statuses = pod.status.container_statuses or []
            terminated = [cs.last_state.terminated for cs in statuses
                          if cs.last_state and cs.last_state.terminated and cs.last_state.terminated.reason]
            last_t = max(terminated, key=lambda t: _aware(t.finished_at) or datetime.min.replace(tzinfo=UTC),
                         default=None)
            started = [_aware(cs.state.running.started_at) for cs in statuses
                       if cs.state and cs.state.running and cs.state.running.started_at]
            waiting = next(
                (cs.state.waiting.reason for cs in statuses if cs.state and cs.state.waiting and cs.state.waiting.reason),
                None,
            )
            out.append(
                PodStatus(
                    service=service,
                    pod=pod.metadata.name,
                    ready=bool(statuses) and all(cs.ready for cs in statuses),
                    restarts=sum(cs.restart_count or 0 for cs in statuses),
                    phase=pod.status.phase or "",
                    last_terminated_reason=last_t.reason if last_t else None,
                    waiting_reason=waiting,
                    created_at=_aware(pod.metadata.creation_timestamp),
                    started_at=max(started, default=None),
                    last_terminated_at=_aware(last_t.finished_at) if last_t else None,
                )
            )
        return out

    # ---------------- sổ thay đổi (G5-26.2) ----------------
    def changes(self, window: TimeWindow, services: list[str] | None = None) -> list[ChangeRecord]:
        """Thay đổi trong cửa sổ từ sổ `change_events` (G5-26.1, watcher Deployment + webhook `/changes`), mới nhất
        trước. Postgres nếu có `DATABASE_URL`, không thì sổ bộ nhớ của process."""
        from src.services.change_log import get_change_store

        events = get_change_store(self.settings).list(window.start, window.end, services)
        return [ChangeRecord(at=_aware(e.at), service=e.service, source=e.source, kind=e.kind, summary=e.summary,
                             actor=e.actor, ref=e.ref, revision=e.revision, id=e.id) for e in events]

    # ---------------- K8s logs (rca-reader) ----------------
    def _core(self):
        if self._core_v1 is None:
            from src.services.k8s import core_v1

            self._core_v1 = core_v1()
        return self._core_v1

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        profile = get_profile(self.settings)
        ns = profile.namespace
        core = self._core()
        pods = core.list_namespaced_pod(ns, label_selector=profile.pod_selector(service)).items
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


def _aware(dt: datetime | None) -> datetime | None:
    """Thời điểm từ K8s client (đã là datetime); thiếu tzinfo thì coi là UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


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
