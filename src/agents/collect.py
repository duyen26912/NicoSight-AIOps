"""Thu thập bằng chứng cho top-5 nghi phạm (MVP-03) — chỉ đọc, xác định, không LLM.

Agent MVP không tự gọi tool: code đọc sẵn mọi nguồn cho 5 nghi phạm, ghi từng quan sát vào
`EvidenceLedger` (có ID), rồi LLM chỉ việc suy luận trên sổ đó và trích ID. Nhờ vậy:
- mọi evidence trong kết luận đều truy ngược được dữ liệu thật (grounding đo tự động);
- số lời gọi LLM cố định (1, tối đa 2 khi phải sửa JSON) → chi phí và thời gian dự đoán được.

Nguồn: sổ thay đổi (`ds.changes`, G5-26.2, chỉ live: deploy / đổi cấu hình / scale trong cửa sổ), golden signals (`ds.metrics`), tài nguyên (`ds.resources`: live cpu_cores / memory / restart…; replay cpu / memory / diskio / socket / workload), trạng thái pod
(`ds.pods`, chỉ live), log lỗi (`ds.logs`), trace (`ds.traces`), cạnh gọi lỗi (service graph: tổng lỗi cả cửa sổ, p99 theo cạnh `ds.edge_latency`,
tỉ lệ lỗi theo cạnh có so nền `ds.edge_errors`), alert.
Lỗi đọc một nguồn không chặn các nguồn khác: ghi vào `notes` để LLM biết thiếu gì.

G4-02.2: mỗi nguồn là một hàm đọc `read_*` (nhận danh sách service, ghi vào sổ). `collect_evidence()` gọi chúng
cho top-5 theo đúng thứ tự cũ (sổ evidence giống hệt trước refactor), và tool chỉ đọc của agent ReAct
(`tools/observability.py`) gọi lại CHÍNH các hàm này cho từng service.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from statistics import fmean, median
from typing import Protocol

from src.datasources.base import DataSource, LogLine, MetricSeries, TimeWindow
from src.evidence.deviation import SIGNAL_LABELS, deviations, raised
from src.evidence.fault_hint import hint_evidence
from src.evidence.topology import ROOT_CLIENT, ServiceGraph, uninstrumented
from src.models.incident import SEVERITY_SEV, Alert
from src.models.rca import Evidence, EvidenceSource, Suspect

logger = logging.getLogger("itops.agents.collect")

LOG_LIMIT = 200  # số dòng log đọc mỗi service
TRACE_LIMIT = 20  # số trace đọc mỗi service
MAX_CHANGES = 10  # G5-26.2: số thay đổi tối đa đưa vào sổ evidence (mới nhất)
CHANGE_SUMMARY_CHARS = 200  # summary thay đổi có thể đến từ hệ ngoài: cắt ngắn


class EvidenceSink(Protocol):
    """Chỗ ghi quan sát: `EvidenceLedger`, hoặc lớp bọc của tool để biết lần đọc này sinh ra ID nào."""

    def add(
        self,
        source: EvidenceSource,
        text: str,
        *,
        service: str | None = None,
        observed_at: datetime | None = None,
        ref: dict | None = None,
    ) -> Evidence: ...

    def __len__(self) -> int: ...

_ERROR_LINE = re.compile(
    r"\b(error|err|exception|fatal|panic|fail(ed|ure)?|oom(killed)?|crashloopbackoff|out of memory|refused|timeout|timed out|"
    r"unavailable|deadline exceeded|reset by peer|traceback)\b",
    re.IGNORECASE,
)
_LEADING_TS = re.compile(r"^\S*\d{4}-\d{2}-\d{2}T\S+\s+")
_LEADING_TS_VALUE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?Z\s")


@dataclass
class CollectReport:
    notes: list[str] = field(default_factory=list)  # nguồn đọc lỗi / không có dữ liệu
    counts: dict[str, int] = field(default_factory=dict)  # số evidence theo nguồn đọc


def collect_evidence(
    ds: DataSource,
    window: TimeWindow,
    graph: ServiceGraph,
    top5: list[Suspect],
    alerts: list[Alert],
    ledger: EvidenceSink,
) -> CollectReport:
    report = CollectReport()
    services = [s.service for s in top5]
    split = {s.service: split_point(window, s.first_anomaly_at) for s in top5}

    def guarded(name: str, fn) -> None:
        before = len(ledger)
        try:
            fn()
        except Exception as e:  # một nguồn hỏng không được chặn cả lần chẩn đoán
            logger.warning("collect %s lỗi: %s", name, e)
            report.notes.append(f"Không đọc được {name}: {type(e).__name__}: {str(e)[:120]}")
        report.counts[name.split(" ")[0]] = report.counts.get(name.split(" ")[0], 0) + len(ledger) - before

    read_alerts(alerts, ledger)
    kept: list[MetricSeries] = []  # chuỗi đã đọc, dùng lại cho gợi ý loại lỗi (không đọc nguồn lần 2)
    guarded("metrics", lambda: read_golden_signals(ds, window, services, split, ledger, keep=kept))
    if getattr(ds, "resources", None) is not None:
        guarded("resources", lambda: read_resources(ds, window, services, split, ledger, keep=kept))
    if getattr(ds, "edge_latency", None) is not None:
        guarded("edges", lambda: read_edge_latency(ds, window, services, split, ledger))
    if getattr(ds, "edge_errors", None) is not None:
        guarded("edge_errors", lambda: read_edge_error_ratio(ds, window, services, split, ledger))
    has_pods = getattr(ds, "pods", None) is not None
    for svc in services:
        if has_pods:
            guarded(f"pods {svc}", lambda svc=svc: read_pods(ds, svc, window, ledger))
        guarded(f"logs {svc}", lambda svc=svc: read_logs(ds, svc, window, ledger))
        if svc in uninstrumented():
            report.notes.append(f"{svc} không phát span (không có tracing): chỉ thấy qua span client của caller.")
        else:
            guarded(f"traces {svc}", lambda svc=svc: read_traces(ds, svc, window, ledger))
    guarded("topology", lambda: read_edge_errors(graph, set(services), ledger))
    guarded("fault_hint", lambda: read_fault_hint(kept, fault_hint_cuts(ds, services, split), ledger))
    if getattr(ds, "changes", None) is not None:  # G5-26.2: chỉ live (replay không có sổ thay đổi)
        app = (graph.nodes | set(services) | {a.service for a in alerts if a.service}) - {ROOT_CLIENT}
        guarded("changes", lambda: read_changes(ds, window, sorted(app), ledger, first_alert_at(alerts)))
    return report


# ---------------- hàm đọc theo nguồn (dùng chung cho collect_evidence và tool của agent ReAct) ----------------
def read_alerts(alerts: list[Alert], sink: EvidenceSink) -> None:
    for a in alerts:
        sink.add(
            "metrics",
            f"Alert {a.name} ({SEVERITY_SEV[a.severity]}, {a.status}) trên {a.service or '?'} lúc {a.starts_at:%H:%M:%S}"
            + (f": {a.summary}" if a.summary else ""),
            service=a.service,
            observed_at=a.starts_at,
            ref={"tool": "alert", "source": a.source, "dedup_key": a.dedup_key},
        )


def read_golden_signals(ds: DataSource, window: TimeWindow, services: list[str], split: dict[str, datetime],
                        sink: EvidenceSink, keep: list[MetricSeries] | None = None) -> None:
    """Golden signals (error ratio / p99 / request rate) nền → gần đây. Chỉ ghi service có mốc trong `split`.
    `keep`: nếu có, nối các chuỗi đã đọc vào đó (G4-11: gợi ý loại lỗi dùng lại, không đọc nguồn lần 2)."""
    series = ds.metrics(window, services)
    if keep is not None:
        keep.extend(series)
    _series_evidence(series, split, sink, "metrics.golden")


def read_resources(ds: DataSource, window: TimeWindow, services: list[str], split: dict[str, datetime],
                   sink: EvidenceSink, keep: list[MetricSeries] | None = None) -> bool:
    """CPU / memory / throttle / restart (live); cpu / memory / diskio / socket / workload (replay). False khi
    datasource không có `resources` (không đọc gì). `keep` như `read_golden_signals`."""
    resources = getattr(ds, "resources", None)
    if resources is None:
        return False
    series = resources(window, services)
    if keep is not None:
        keep.extend(series)
    _series_evidence(series, split, sink, "metrics.resources")
    return True


def fault_hint_cuts(ds: DataSource, services: list[str], split: dict[str, datetime]) -> dict[str, datetime]:
    """Mốc đo gợi ý loại lỗi (G4-11): replay = `alert_time` như thẻ sự cố Train; live = mốc chia của từng nghi phạm."""
    alert_time = getattr(ds, "alert_time", None)
    return {svc: alert_time for svc in services} if alert_time else {s: split[s] for s in services if s in split}


def read_fault_hint(series: list[MetricSeries], cuts: dict[str, datetime], sink: EvidenceSink) -> None:
    """Một dòng "Gợi ý thống kê loại lỗi" / service trong `cuts` (G4-11, `src/evidence/fault_hint.py`), từ chuỗi đã đọc
    bằng `read_golden_signals` / `read_resources` (truyền `keep`)."""
    hint_evidence(series, cuts, sink)


def read_edge_latency(ds: DataSource, window: TimeWindow, services: list[str], split: dict[str, datetime],
                      sink: EvidenceSink, touching: str | None = None) -> bool:
    """p99 theo cạnh gọi đo phía caller. `touching`: chỉ ghi cạnh có một đầu là service này (tool theo service).
    False khi datasource không có `edge_latency`."""
    edge_latency = getattr(ds, "edge_latency", None)
    if edge_latency is None:
        return False
    series = edge_latency(window, services)
    if touching is not None:
        series = [ms for ms in series if touching in ms.service.split("->")]
    _edge_latency_evidence(series, split, sink)
    return True


def read_edge_error_ratio(ds: DataSource, window: TimeWindow, services: list[str], split: dict[str, datetime],
                          sink: EvidenceSink, touching: str | None = None) -> bool:
    """Tỉ lệ lỗi theo cạnh gọi có so nền (G3-07), đo phía caller, gắn vào callee. `touching` như `read_edge_latency`.
    False khi datasource không có `edge_errors`."""
    edge_errors = getattr(ds, "edge_errors", None)
    if edge_errors is None:
        return False
    series = edge_errors(window, services)
    if touching is not None:
        series = [ms for ms in series if touching in ms.service.split("->")]
    _edge_error_evidence(series, split, sink)
    return True


def read_pods(ds: DataSource, service: str, window: TimeWindow, sink: EvidenceSink) -> bool:
    """Trạng thái pod (chỉ live). False khi datasource không có `pods`."""
    pods = getattr(ds, "pods", None)
    if pods is None:
        return False
    _pod_evidence(pods(service), service, sink, window)
    return True


def read_logs(ds: DataSource, service: str, window: TimeWindow, sink: EvidenceSink, limit: int = LOG_LIMIT) -> None:
    _log_evidence(ds.logs(service, window, limit=limit), service, sink, window)


def read_traces(ds: DataSource, service: str, window: TimeWindow, sink: EvidenceSink, limit: int = TRACE_LIMIT) -> None:
    _trace_evidence(ds, service, window, sink, limit=limit)


def read_edge_errors(graph: ServiceGraph, services: set[str], sink: EvidenceSink) -> None:
    _edge_evidence(graph, services, sink)


def first_alert_at(alerts) -> datetime | None:
    """Lúc alert sớm nhất của incident bắt đầu firing (mốc so sánh thời gian cho thay đổi)."""
    starts = [a.starts_at for a in alerts or () if getattr(a, "starts_at", None)]
    return min(starts) if starts else None


def read_changes(ds: DataSource, window: TimeWindow, services: list[str] | None, sink: EvidenceSink,
                 first_alert: datetime | None = None, limit: int = MAX_CHANGES) -> bool:
    """Thay đổi (deploy / đổi cấu hình / scale) trong cửa sổ từ sổ `change_events` (G5-26.2, chỉ live).

    Chỉ service của app (`services`, None = mọi service), tối đa `limit` thay đổi mới nhất. `summary` có thể đến từ hệ
    ngoài: cắt ngắn, đặt trong ngoặc «» như dữ liệu. Thay đổi do HITL ghi rõ là hành động khắc phục, không phải nguyên
    nhân. False khi datasource không có `changes`.

    Thời điểm so với **alert đầu tiên của incident** (`first_alert`), không so với `first_anomaly_at` của ranking: ở live
    mốc đó có thể sớm hơn lỗi thật vài phút (change point BOCPD sớm + nhiễu nhỏ trên chuỗi gần hằng số vượt 3·IQR),
    lần thử bad-deploy đầu tiên trên testing (03/12) ghi "4 phút sau khi bất thường" cho chính bản deploy gây lỗi."""
    changes = getattr(ds, "changes", None)
    if changes is None:
        return False
    wanted = set(services) if services is not None else None
    items = [c for c in changes(window, None) if wanted is None or c.service in wanted]
    items.sort(key=lambda c: c.at, reverse=True)
    for c in items[:limit]:
        _change_evidence(c, sink, first_alert)
    return True


def _span(seconds: float) -> str:
    s = int(round(abs(seconds)))
    return f"{s // 60} phút {s % 60} giây" if s >= 60 else f"{s} giây"


def _change_evidence(c, sink: EvidenceSink, first_alert: datetime | None) -> None:
    when = f"lúc {c.at:%H:%M:%S}"
    if first_alert is not None:
        delta = (first_alert - c.at).total_seconds()
        when += f" ({_span(delta)} {'trước' if delta >= 0 else 'sau'} alert đầu tiên của incident, {first_alert:%H:%M:%S})"
    summary = " ".join(str(c.summary or "").split())[:CHANGE_SUMMARY_CHARS]
    if c.source == "hitl":
        head = f"Hành động khắc phục qua HITL (chính hệ thống chạy, KHÔNG phải nguyên nhân) trên {c.service} {when}"
    else:
        origin = {"k8s": "Deployment", "cicd": "CI/CD", "manual": "báo tay"}.get(c.source, c.source)
        head = f"Thay đổi {c.kind} trên {c.service} {when} [{origin}]"
    text = head + (f": «{summary}»" if summary else "") + (f" (bởi {c.actor[:60]})" if c.actor else "")
    sink.add("changes", text, service=c.service, observed_at=c.at,
             ref={"tool": "change_log", "id": c.id, "source": c.source, "kind": c.kind, "revision": c.revision,
                  "ref": (c.ref or "")[:120] or None})


def split_point(window: TimeWindow, first_anomaly: datetime | None) -> datetime:
    """Mốc chia nền / gần đây: thời điểm bất thường đầu tiên (nếu ranking có), không thì 2/3 cửa sổ."""
    if first_anomaly and window.start < first_anomaly < window.end:
        return first_anomaly
    return window.start + window.duration * 2 / 3


# ---------------- metrics ----------------
_FMT = {
    "latency_p99_seconds": ("p99 latency", lambda v: f"{v * 1000:.0f}ms"),
    "error_ratio": ("tỉ lệ lỗi", lambda v: f"{v:.1%}"),
    "request_rate": ("lưu lượng", lambda v: f"{v:.2f} req/s"),
    "cpu_cores": ("CPU", lambda v: f"{v:.3f} core"),
    "cpu_throttle_ratio": ("CPU bị throttle", lambda v: f"{v:.0%}"),
    "memory_bytes": ("memory", lambda v: f"{v / 2**20:.0f}MiB"),
    "memory_limit_ratio": ("memory/limit", lambda v: f"{v:.0%}"),
}


def _is_anomalous(signal: str, base: float, recent: float, peak: float) -> bool:
    if signal == "error_ratio":
        return recent - base >= 0.02
    if signal == "request_rate":
        return base > 0.05 and (recent < base * 0.5 or recent > base * 2)
    if signal == "cpu_throttle_ratio":
        return recent - base >= 0.2
    if signal == "memory_limit_ratio":
        return peak >= 0.85 or recent - base >= 0.15
    return recent > max(base * 1.5, base + _MIN_ABS.get(signal, 0.0))


_MIN_ABS = {"latency_p99_seconds": 0.05, "cpu_cores": 0.05, "memory_bytes": 20 * 2**20}


def _with_query(ref: dict, query: str | None) -> dict:
    """Thêm PromQL đã chạy (`MetricSeries.query`, G4-23) vào ref cho deeplink Prometheus. Không có (replay) thì giữ
    nguyên ref: evidence replay không đổi. `ref` không vào prompt (`EvidenceLedger.render` chỉ dùng `text`)."""
    return {**ref, "query": query} if query else ref


# Tín hiệu tài nguyên của replay RCAEval (`src/datasources/replay.py` giữ nguyên tên indicator, đơn vị chưa rõ nên
# không gắn đơn vị; nhãn lấy từ `SIGNAL_LABELS` cho khớp thẻ Train). `error` của RCAEval không đưa vào: đã có
# `error_ratio` từ trace.
# Đo trên Train (4aeb3fc, trước khi thêm `ZERO_BASE_MIN` của src/evidence/deviation.py): tín hiệu đúng loại lỗi ở service gốc được đánh dấu —
# re1-ob cpu 25/25, mem 25/25; re2-ss cpu 15/15, disk 9/14, mem 15/15, socket 5/15. Tín hiệu thô của service không
# phải gốc bị đánh dấu — cpu 76/838, diskio 5/239, socket 29/361, workload 18/449.
_RAW_FMT = {
    "cpu": (SIGNAL_LABELS["cpu"], lambda v: f"{v:.2f}"),
    "diskio": (SIGNAL_LABELS["diskio"], lambda v: f"{v:.3g}"),
    "socket": (SIGNAL_LABELS["socket"], lambda v: f"{v:.0f}"),
    "workload": (SIGNAL_LABELS["workload"], lambda v: f"{v:.3g}"),
}


def _raw_anomaly(ms: MetricSeries, cut: datetime) -> tuple[bool, str]:
    """Dấu `[bất thường]` và chuỗi `(×tỉ lệ)` cho tín hiệu replay, theo `raised()` của `src.evidence.deviation`.

    Cùng thước với thẻ sự cố Train (G4-07): z theo IQR của nền VÀ lệch tương đối ≥ 10%, nên không ăn theo ngưỡng
    tuyệt đối của tín hiệu live (đơn vị replay khác). Cố ý chỉ xét trung bình sau mốc chia (không xét giá trị
    "hiện tại" như nhánh live), để cùng thước với thẻ Train. Nền ~0 (không có tỉ lệ) → theo `ZERO_BASE_MIN`.
    Nền < MIN_NORMAL điểm thì không đo được → không dấu, không tỉ lệ (dòng vẫn được ghi, vì `_series_evidence`
    chỉ cần ≥ 2 điểm nền).
    """
    devs = deviations([ms], cut)
    if not devs:
        return False, ""
    d = devs[0]
    anomalous = raised(d, fmean(s.value for s in ms.samples if s.ts >= cut))
    return anomalous, (f" (×{d.ratio:g})" if d.ratio is not None and d.ratio > 0 else "")


def _series_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceSink, tool: str) -> None:
    """Một dòng evidence / (service, tín hiệu): nền (median trước mốc chia) → gần đây (trung bình), hiện tại, đỉnh.

    Tín hiệu live (`_FMT`) đánh dấu theo `_is_anomalous`; tín hiệu tài nguyên của replay (`_RAW_FMT`: cpu, diskio,
    socket, workload) đánh dấu theo `raised()` (xem `_raw_anomaly`) và ghi thêm `(×tỉ lệ)` sau giá trị gần đây.
    """
    for ms in sorted(series, key=lambda m: (m.service, m.signal)):
        cut = split.get(ms.service)
        if cut is None:
            continue
        base = [s.value for s in ms.samples if s.ts < cut]
        recent = [s for s in ms.samples if s.ts >= cut]
        if len(base) < 2 or not recent:
            continue
        if ms.signal == "restarts":
            delta = max(0.0, recent[-1].value - base[0])
            if delta >= 1:
                ledger.add("metrics", f"{ms.service} restart {delta:.0f} lần trong cửa sổ", service=ms.service,
                           observed_at=recent[-1].ts, ref=_with_query({"tool": tool, "signal": "restarts"}, ms.query))
            continue
        if ms.signal in _FMT:
            label, fmt = _FMT[ms.signal]
        elif ms.signal in _RAW_FMT:
            label, fmt = _RAW_FMT[ms.signal]
        else:
            continue
        b, r, last = median(base), fmean(s.value for s in recent), recent[-1].value
        peak = max(recent, key=lambda s: s.value)
        ratio = ""
        if ms.signal in _FMT:
            # Xét cả giá trị mới nhất: lỗi đang tăng dần (rò rỉ memory) bị trung bình "gần đây" che mất.
            anomalous = _is_anomalous(ms.signal, b, r, peak.value) or _is_anomalous(ms.signal, b, last, peak.value)
        else:
            anomalous, ratio = _raw_anomaly(ms, cut)
        tag = " [bất thường]" if anomalous else ""
        ledger.add(
            "metrics",
            f"{ms.service} {label}: nền {fmt(b)} → gần đây {fmt(r)}{ratio}, hiện tại {fmt(last)}, "
            f"đỉnh {fmt(peak.value)} lúc {peak.ts:%H:%M:%S}{tag}",
            service=ms.service,
            observed_at=peak.ts,
            # G6-17: metric không bất thường loại trừ giả thuyết, không ủng hộ root cause (signal_source)
            ref=_with_query({"tool": tool, "signal": ms.signal, "split_at": cut.isoformat()}
                            | ({} if anomalous else {"normal": True}), ms.query),
        )


def _edge_latency_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceSink) -> None:
    """p99 theo cạnh gọi, đo phía caller (G3-05). Gắn vào callee: đây là thời gian caller chờ callee trả lời.

    Độ trễ mạng tiêm vào callee không có trong span server của callee (trace của nó vẫn ~0ms) mà hiện ở đây; callee
    không tracing cũng có số. Mốc nền / gần đây lấy theo callee nếu callee trong top-5, không thì theo caller.

    Chỉ ghi cạnh bất thường: bucket histogram service_graph thô (p99 nền thường kẹt ở 5–10ms, cả khi callee đang
    hỏng mà trả lỗi nhanh), nên cạnh "bình thường" không phải bằng chứng loại trừ callee (bench b1 c04, c06).
    """
    for ms in sorted(series, key=lambda m: m.service):
        client, _, server = ms.service.partition("->")
        cut = split.get(server) or split.get(client)
        if cut is None:
            continue
        base = [s.value for s in ms.samples if s.ts < cut]
        recent = [s for s in ms.samples if s.ts >= cut]
        if len(base) < 2 or not recent:
            continue
        b, r, last = median(base), fmean(s.value for s in recent), recent[-1].value
        peak = max(recent, key=lambda s: s.value)
        anomalous = _is_anomalous("latency_p99_seconds", b, r, peak.value) or _is_anomalous(
            "latency_p99_seconds", b, last, peak.value)
        if not anomalous:
            continue
        ms_ = lambda v: f"{v * 1000:.0f}ms"  # noqa: E731
        ledger.add(
            "traces",
            f"Lời gọi {client} → {server} (đo phía {client}) p99: nền {ms_(b)} → gần đây {ms_(r)}, "
            f"hiện tại {ms_(last)}, đỉnh {ms_(peak.value)} lúc {peak.ts:%H:%M:%S} [bất thường]",
            service=server,
            observed_at=peak.ts,
            ref=_with_query({"tool": "service_graph.client_latency", "client": client, "server": server,
                             "split_at": cut.isoformat()}, ms.query),
        )


_MIN_FAILED_CALLS = 5  # dưới ngưỡng này thì tỉ lệ lỗi tăng chỉ là nhiễu của cạnh ít lưu lượng


def _edge_error_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceSink) -> None:
    """Tỉ lệ lỗi theo cạnh gọi, có so nền, đo phía caller (G3-07). Gắn vào callee.

    Vì sao cần: callee chết thì lời gọi lỗi ngay, p99 cạnh không tăng (`_edge_latency_evidence` không thấy), còn
    `_edge_evidence` chỉ ghi tổng lỗi cả cửa sổ nên sự cố ngắn bị pha loãng (bench b1 c06). Ở đây so tỉ lệ lỗi
    (tổng lời gọi lỗi / tổng lời gọi, tức theo lưu lượng, không phải trung bình các tỉ lệ) trước và sau mốc chia.

    Bất thường = tỉ lệ gần đây − nền ≥ 2 điểm % (`_is_anomalous`) VÀ số lời gọi lỗi gần đây ước tính ≥ `_MIN_FAILED_CALLS`.
    Ngưỡng số lỗi là bắt buộc: cạnh ít lưu lượng nhiễu nặng (đo 25/11 lúc yên: một cạnh ~0,09 req/s có tỉ lệ 2 phút
    lên 25% chỉ vì vài lời gọi). Chỉ ghi cạnh bất thường; cạnh bình thường không phải bằng chứng loại trừ.

    Giới hạn: `rate()` bỏ sót lần lỗi đầu tiên khi chuỗi failed mới xuất hiện; cạnh không có nền (không có request
    trước mốc chia) thì không kết luận. Số lời gọi lỗi là ước tính = lỗi/s trung bình gần đây × số giây từ mốc chia.
    Mốc chia lấy theo callee nếu trong top-5, không thì theo caller (như p99 cạnh).
    """
    from src.datasources.live import EDGE_FAILED_SIGNAL, EDGE_REQUEST_SIGNAL  # lazy: không kéo httpx vào replay

    edges: dict[str, dict[str, MetricSeries]] = {}
    for ms in series:
        edges.setdefault(ms.service, {})[ms.signal] = ms
    for name in sorted(edges):
        req, failed = edges[name].get(EDGE_REQUEST_SIGNAL), edges[name].get(EDGE_FAILED_SIGNAL)
        client, _, server = name.partition("->")
        cut = split.get(server) or split.get(client)
        if req is None or failed is None or not server or cut is None:
            continue
        fail_at = {s.ts: s.value for s in failed.samples}
        pairs = [(s.ts, s.value, fail_at.get(s.ts, 0.0)) for s in req.samples]  # mốc theo chuỗi request
        base = [p for p in pairs if p[0] < cut]
        recent = [p for p in pairs if p[0] >= cut]
        if len(base) < 2 or not recent:
            continue
        base_req, recent_req = sum(p[1] for p in base), sum(p[1] for p in recent)
        if not (math.isfinite(base_req) and math.isfinite(recent_req)) or base_req <= 0 or recent_req <= 0:
            continue
        b, r = sum(p[2] for p in base) / base_req, sum(p[2] for p in recent) / recent_req
        n_failed = fmean(p[2] for p in recent) * (pairs[-1][0] - cut).total_seconds()
        peak = max((p for p in recent if p[1] > 0), key=lambda p: p[2] / p[1])
        peak_ratio = peak[2] / peak[1]
        if not _is_anomalous("error_ratio", b, r, peak_ratio) or n_failed < _MIN_FAILED_CALLS:
            continue
        ledger.add(
            "traces",
            f"Lời gọi {client} → {server} (đo phía {client}) tỉ lệ lỗi: nền {b:.1%} → gần đây {r:.1%} "
            f"(khoảng {n_failed:.0f} lời gọi lỗi), đỉnh {peak_ratio:.1%} lúc {peak[0]:%H:%M:%S} [bất thường]",
            service=server,
            observed_at=peak[0],
            ref=_with_query({"tool": "service_graph.edge_errors", "client": client, "server": server,
                             "split_at": cut.isoformat()},
                            f"{failed.query} / {req.query}" if failed.query and req.query else None),
        )


# ---------------- pods / logs ----------------
def _pod_evidence(pods, svc: str, ledger: EvidenceSink, window: TimeWindow) -> None:
    """Trạng thái pod, chỉ nói sự kiện (pod mới, container kết thúc / khởi động lại) xảy ra từ đầu cửa sổ.

    Không đưa số restart tích luỹ hay lý do kết thúc của lần trước cửa sổ (MVP-27): OOM của sự cố hôm qua, hay
    restart do reboot node, không phải bằng chứng cho sự cố này. Thiếu mốc thời gian (datasource cũ) → không nói.
    """
    if not pods:
        ledger.add("logs", f"{svc}: không có pod nào đang tồn tại", service=svc, ref={"tool": "k8s.pods"})
        return

    def in_window(t: datetime | None) -> bool:
        return t is not None and t >= window.start  # pods() đọc lúc chẩn đoán, có thể sau window.end

    for p in pods:
        bits = [f"ready={'có' if p.ready else 'KHÔNG'}"]
        if p.waiting_reason:
            bits.append(f"đang {p.waiting_reason}")
        events: list[datetime] = []
        if in_window(p.created_at):
            bits.append(f"pod MỚI được tạo lúc {p.created_at:%H:%M:%S} (pod trước đó đã bị xoá / thay thế)")
            events.append(p.created_at)
        if p.last_terminated_reason and in_window(p.last_terminated_at):
            bits.append(f"container kết thúc lúc {p.last_terminated_at:%H:%M:%S}, lý do {p.last_terminated_reason}")
            events.append(p.last_terminated_at)
        elif p.restarts and in_window(p.started_at) and not in_window(p.created_at):
            bits.append(f"container khởi động lại lúc {p.started_at:%H:%M:%S}")
            events.append(p.started_at)
        if not events:
            bits.append("không có pod mới / restart / container kết thúc trong cửa sổ")
        ref: dict = {"tool": "k8s.pods", "pod": p.pod, "snapshot": _pod_snapshot(p)}
        if not events and p.ready and not p.waiting_reason:
            ref["normal"] = True  # G6-17: pod khoẻ, không sự kiện → không tính vào luật ≥ 2 nguồn (signal_source)
        ledger.add(
            "logs",
            f"Pod {p.pod}: " + ", ".join(bits),
            service=svc,
            observed_at=min(events) if events else None,
            ref=ref,
        )


def _iso(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


def _pod_snapshot(p) -> dict:
    """G6-17 (F): trạng thái pod đọc lúc chẩn đoán, lưu trong `ref` (không vào text, LLM không thấy) để xem lại khi pod
    đã bị xoá / thay (rollout restart). Số restart / lý do kết thúc là tích luỹ cả đời pod, đi kèm mốc thời gian."""
    return {
        "phase": p.phase or None,
        "ready": p.ready,
        "restarts": p.restarts,
        "waiting_reason": p.waiting_reason,
        "last_terminated_reason": p.last_terminated_reason,
        "last_terminated_at": _iso(p.last_terminated_at),
        "created_at": _iso(p.created_at),
        "started_at": _iso(p.started_at),
    }


LOG_SNAPSHOT_LINES = 10  # G6-17 (F): số dòng lỗi lưu nguyên văn trong ref (text cho LLM vẫn 2 mẫu)
LOG_SNAPSHOT_CHARS = 400


def _log_snapshot(errors: list[LogLine]) -> list[dict]:
    """Các dòng lỗi mới nhất (giờ, pod, có phải log của container trước restart), lưu trong `ref` để kiểm lại sau khi pod
    bị xoá; `kubectl logs` lúc xem lại thường NotFound."""
    out = []
    for ln in reversed(errors[-LOG_SNAPSHOT_LINES:]):
        out.append({
            "at": _iso(_line_time(ln.line)),
            "pod": ln.pod,
            "previous": ln.previous,
            "line": _LEADING_TS.sub("", ln.line).strip()[:LOG_SNAPSHOT_CHARS],
        })
    return out


def _line_time(line: str) -> datetime | None:
    """Mốc thời gian đầu dòng (`timestamps=True` của K8s, RFC3339 nano). Không có → None."""
    m = _LEADING_TS_VALUE.match(line)
    if not m:
        return None
    frac = (m.group(2) or "")[:7]  # .123456789 → .123456
    try:
        return datetime.fromisoformat(m.group(1) + frac + "+00:00")
    except ValueError:
        return None


def _log_evidence(lines: list[LogLine], svc: str, ledger: EvidenceSink, window: TimeWindow) -> None:
    # Log của container trước restart không lọc được ở API (previous=true bỏ qua since_seconds): bỏ dòng trước
    # cửa sổ ở đây (MVP-27), không thì log của sự cố cũ thành bằng chứng cho sự cố này.
    lines = [ln for ln in lines if (t := _line_time(ln.line)) is None or t >= window.start]
    errors = [ln for ln in lines if _ERROR_LINE.search(ln.line)]
    previous = [ln for ln in lines if ln.previous]
    if not errors:
        ledger.add("logs", f"{svc}: không thấy dòng log lỗi trong {len(lines)} dòng gần nhất", service=svc,
                   ref={"tool": "k8s.logs", "normal": True})  # G6-17: không tính vào luật ≥ 2 nguồn
        return
    samples: list[str] = []
    for ln in reversed(errors):
        msg = _LEADING_TS.sub("", ln.line).strip()[:160]
        if msg not in samples:
            samples.append(msg)
        if len(samples) == 2:
            break
    prev_note = f" ({len(previous)} dòng của container trước khi restart)" if previous else ""
    ledger.add(
        "logs",
        f"{svc}: {len(errors)}/{len(lines)} dòng log lỗi{prev_note}; ví dụ: " + " | ".join(samples),
        service=svc,
        ref={"tool": "k8s.logs", "pods": sorted({ln.pod for ln in errors}), "since": _iso(window.start),
             "scanned": len(lines), "lines": _log_snapshot(errors)},
    )


# ---------------- traces / topology ----------------
def _trace_evidence(ds: DataSource, svc: str, window: TimeWindow, ledger: EvidenceSink, limit: int = TRACE_LIMIT) -> None:
    traces = ds.traces(svc, window, limit=limit)
    if not traces:
        return
    errs = [t for t in traces if t.error]
    slow = max(traces, key=lambda t: t.duration_ms)
    ledger.add(
        "traces",
        f"{svc}: {len(errs)}/{len(traces)} trace gần nhất có span lỗi; thời lượng trung vị "
        f"{median(t.duration_ms for t in traces):.0f}ms, chậm nhất {slow.duration_ms:.0f}ms ({slow.operation})",
        service=svc,
        observed_at=slow.start,
        ref={"tool": "jaeger.traces", "slowest_trace_id": slow.trace_id, "error_trace_ids": [t.trace_id for t in errs[:3]]},
    )


def _edge_evidence(graph: ServiceGraph, services: set[str], ledger: EvidenceSink) -> None:
    """Cạnh gọi có lỗi (service graph đo từ span client) — vẫn thấy được cả khi callee không có tracing."""
    for e in sorted(graph.edges.values(), key=lambda e: -e.failed):
        if e.static or e.failed <= 0 or not ({e.client, e.server} & services):
            continue
        ratio = e.failed / e.requests if e.requests else 1.0
        ledger.add(
            "traces",
            f"Lời gọi {e.client} → {e.server}: {e.failed:.0f}/{e.requests:.0f} lỗi ({ratio:.0%}) trong cửa sổ",
            service=e.server,
            ref={"tool": "service_graph", "client": e.client, "server": e.server},
        )
