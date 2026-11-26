"""Thu thập bằng chứng cho top-5 nghi phạm (MVP-03) — chỉ đọc, xác định, không LLM.

Agent MVP không tự gọi tool: code đọc sẵn mọi nguồn cho 5 nghi phạm, ghi từng quan sát vào
`EvidenceLedger` (có ID), rồi LLM chỉ việc suy luận trên sổ đó và trích ID. Nhờ vậy:
- mọi evidence trong kết luận đều truy ngược được dữ liệu thật (grounding đo tự động);
- số lời gọi LLM cố định (1, tối đa 2 khi phải sửa JSON) → chi phí và thời gian dự đoán được.

Nguồn: golden signals (`ds.metrics`), tài nguyên (`ds.resources`: live cpu_cores / memory / restart…; replay cpu / memory / diskio / socket / workload), trạng thái pod
(`ds.pods`, chỉ live), log lỗi (`ds.logs`), trace (`ds.traces`), cạnh gọi lỗi (service graph: tổng lỗi cả cửa sổ, p99 theo cạnh `ds.edge_latency`,
tỉ lệ lỗi theo cạnh có so nền `ds.edge_errors`), alert.
Lỗi đọc một nguồn không chặn các nguồn khác: ghi vào `notes` để LLM biết thiếu gì.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from statistics import fmean, median

from src.datasources.base import DataSource, LogLine, MetricSeries, TimeWindow
from src.evidence.deviation import SIGNAL_LABELS, deviations, raised
from src.evidence.fault_hint import hint_evidence
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import UNINSTRUMENTED, ServiceGraph
from src.models.incident import Alert
from src.models.rca import Suspect

logger = logging.getLogger("itops.agents.collect")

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
    ledger: EvidenceLedger,
) -> CollectReport:
    report = CollectReport()
    services = [s.service for s in top5]
    split = {s.service: _split_point(window, s.first_anomaly_at) for s in top5}

    def guarded(name: str, fn) -> None:
        before = len(ledger)
        try:
            fn()
        except Exception as e:  # một nguồn hỏng không được chặn cả lần chẩn đoán
            logger.warning("collect %s lỗi: %s", name, e)
            report.notes.append(f"Không đọc được {name}: {type(e).__name__}: {str(e)[:120]}")
        report.counts[name.split(" ")[0]] = report.counts.get(name.split(" ")[0], 0) + len(ledger) - before

    for a in alerts:
        ledger.add(
            "metrics",
            f"Alert {a.name} ({a.severity}, {a.status}) trên {a.service or '?'} lúc {a.starts_at:%H:%M:%S}"
            + (f": {a.summary}" if a.summary else ""),
            service=a.service,
            observed_at=a.starts_at,
            ref={"tool": "alert", "source": a.source, "dedup_key": a.dedup_key},
        )

    read: dict[str, list[MetricSeries]] = {}  # chuỗi đã đọc, dùng lại cho gợi ý loại lỗi (không đọc nguồn lần 2)

    def series_from(name: str, fetch, tool: str) -> None:
        read[name] = fetch(window, services)
        _series_evidence(read[name], split, ledger, tool)

    guarded("metrics", lambda: series_from("metrics", ds.metrics, "metrics.golden"))
    resources = getattr(ds, "resources", None)
    if resources is not None:
        guarded("resources", lambda: series_from("resources", resources, "metrics.resources"))
    edge_latency = getattr(ds, "edge_latency", None)
    if edge_latency is not None:
        guarded("edges", lambda: _edge_latency_evidence(edge_latency(window, services), split, ledger))
    edge_errors = getattr(ds, "edge_errors", None)
    if edge_errors is not None:
        guarded("edge_errors", lambda: _edge_error_evidence(edge_errors(window, services), split, ledger))
    pods = getattr(ds, "pods", None)
    for svc in services:
        if pods is not None:
            guarded(f"pods {svc}", lambda svc=svc: _pod_evidence(pods(svc), svc, ledger, window))
        guarded(f"logs {svc}", lambda svc=svc: _log_evidence(ds.logs(svc, window, limit=200), svc, ledger, window))
        if svc in UNINSTRUMENTED:
            report.notes.append(f"{svc} không phát span (không có tracing): chỉ thấy qua span client của caller.")
        else:
            guarded(f"traces {svc}", lambda svc=svc: _trace_evidence(ds, svc, window, ledger))
    guarded("topology", lambda: _edge_evidence(graph, set(services), ledger))
    # Gợi ý loại lỗi thống kê (G4-11): replay đo tại alert_time như thẻ Train, live tại mốc chia của từng nghi phạm.
    alert_time = getattr(ds, "alert_time", None)
    cuts = {svc: alert_time for svc in services} if alert_time else split
    guarded("fault_hint", lambda: hint_evidence(read.get("metrics", []) + read.get("resources", []), cuts, ledger))
    return report


def _split_point(window: TimeWindow, first_anomaly: datetime | None) -> datetime:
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


def _series_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceLedger, tool: str) -> None:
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
                           observed_at=recent[-1].ts, ref={"tool": tool, "signal": "restarts"})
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
            ref={"tool": tool, "signal": ms.signal, "split_at": cut.isoformat()},
        )


def _edge_latency_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceLedger) -> None:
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
            ref={"tool": "service_graph.client_latency", "client": client, "server": server, "split_at": cut.isoformat()},
        )


_MIN_FAILED_CALLS = 5  # dưới ngưỡng này thì tỉ lệ lỗi tăng chỉ là nhiễu của cạnh ít lưu lượng


def _edge_error_evidence(series: list[MetricSeries], split: dict[str, datetime], ledger: EvidenceLedger) -> None:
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
            ref={"tool": "service_graph.edge_errors", "client": client, "server": server, "split_at": cut.isoformat()},
        )


# ---------------- pods / logs ----------------
def _pod_evidence(pods, svc: str, ledger: EvidenceLedger, window: TimeWindow) -> None:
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
        ledger.add(
            "logs",
            f"Pod {p.pod}: " + ", ".join(bits),
            service=svc,
            observed_at=min(events) if events else None,
            ref={"tool": "k8s.pods", "pod": p.pod},
        )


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


def _log_evidence(lines: list[LogLine], svc: str, ledger: EvidenceLedger, window: TimeWindow) -> None:
    # Log của container trước restart không lọc được ở API (previous=true bỏ qua since_seconds): bỏ dòng trước
    # cửa sổ ở đây (MVP-27), không thì log của sự cố cũ thành bằng chứng cho sự cố này.
    lines = [ln for ln in lines if (t := _line_time(ln.line)) is None or t >= window.start]
    errors = [ln for ln in lines if _ERROR_LINE.search(ln.line)]
    previous = [ln for ln in lines if ln.previous]
    if not errors:
        ledger.add("logs", f"{svc}: không thấy dòng log lỗi trong {len(lines)} dòng gần nhất", service=svc,
                   ref={"tool": "k8s.logs"})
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
        ref={"tool": "k8s.logs", "pods": sorted({ln.pod for ln in errors})},
    )


# ---------------- traces / topology ----------------
def _trace_evidence(ds: DataSource, svc: str, window: TimeWindow, ledger: EvidenceLedger) -> None:
    traces = ds.traces(svc, window, limit=20)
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


def _edge_evidence(graph: ServiceGraph, services: set[str], ledger: EvidenceLedger) -> None:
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
