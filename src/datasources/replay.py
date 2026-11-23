"""RCAEval — chỉ đọc đề mù (G3-15). Nơi DUY NHẤT trong `src/` đọc file RCAEval; không trả inject_time hay đáp án.

Một case đề mù (do `scripts/blind_export.py`, G3-11, sinh) nằm ở `data/rcaeval/blind/<ds>/cases/<case_id>/`:
`task.json` (có `alert_time`, không có `inject_time`), `metrics.csv`, và tùy bộ `traces.csv`, `logs.csv`.

Ánh xạ sang Protocol `DataSource` (cùng tên tín hiệu với live để tầng evidence / agent không phân biệt hai chế độ):
- `metrics.csv` cột `<service>_latency-90` (hoặc `_latency`) → `latency_p99_seconds`: thực là p90, giữ tên golden
  signal để dùng chung ngưỡng và cách hiển thị với live. `_latency-50` bỏ (như RCAEval).
- `traces.csv` → `error_ratio`, `request_rate` theo bucket `max(bước metrics, 15 s)` (metrics RCAEval 1 s / mẫu; 15 s
  gần cửa sổ rate của live), neo ở đầu cửa sổ; chỉ bucket đủ bước (bucket cuối bị cụt bỏ, tránh điểm giả);
  `request_rate` điền 0 cho bucket không có span (service chết vẫn thấy lưu lượng rơi về 0). Topology từ span cha/con
  khác service. `traces()` trả trace mới nhất trước như Jaeger. Bộ không có traces (RE1-OB, RE2-SS — cả bộ Train)
  thì không có các tín hiệu này.
- Cột tài nguyên `<service>_<indicator>` khác latency → `resources()`: `mem` → `memory_bytes` (đã xác nhận là byte);
  các indicator khác giữ NGUYÊN tên (`cpu` — đơn vị chưa rõ, có vẻ là %; `diskio`, `socket`, `workload`, `error`).
- Không có `pods()` / `edge_latency()` (replay không có K8s API) — đúng như ghi chú ở `base.DataSource`.

Cửa sổ mặc định: `alert_time` − 10 phút → + 5 phút (= `live_window_minutes`), kẹp vào khoảng có dữ liệu.

Định dạng đã kiểm trên dữ liệu thật (k3s-docker, 22/11; 1 case Dev chỉ xem số gộp, 2 case Train):
- metrics: cột `time` unix giây, 1 s / mẫu (50/125 case RE1-OB lặp tiêu đề `time`: dùng cột đầu);
  indicator `cpu, mem, latency-50, latency-90, diskio, socket, workload, error`; mem 3e6–4e8 (byte); cpu 0–20 (chưa rõ đơn vị).
- traces: `startTimeMillis` ms (cột `time` là chuỗi "HH:MM", không dùng); `duration` µs (p50 ≈ 2.3 ms, max ≈ 2.4 s);
  `statusCode` gặp `0.0` và trống (đều là OK).
- logs: `time` đọc được; `container_name` như `carts-db` → service `carts`.
Chỉ dùng stdlib (`csv`, `json`): `src/` không phụ thuộc pandas.
"""

from __future__ import annotations

import csv
import json
import math
import re
import statistics
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cached_property
from pathlib import Path

from src.datasources.base import EdgeSample, LogLine, MetricSeries, Sample, TimeWindow, TraceSummary

REPLAY_BEFORE = timedelta(minutes=10)
REPLAY_AFTER = timedelta(minutes=5)
DURATION_TO_MS = 1e-3  # duration của span tính bằng µs (Jaeger) → ms
DEFAULT_STEP_S = 15.0
MIN_TRACE_BUCKET_S = 15.0  # bucket tín hiệu từ trace không nhỏ hơn 15 s (metrics RCAEval 1 s / mẫu: quá nhiễu)
_RESOURCE_NAMES = {"mem": "memory_bytes"}  # đơn vị đã xác nhận trên dữ liệu thật; cpu chưa rõ nên giữ tên gốc
# Khóa task.json của đề mù (khớp TASK_KEYS của scripts/blind_export.py + alert_time). Khóa lạ → từ chối.
TASK_KEYS = frozenset({"case_id", "dataset", "system", "files", "candidate_services", "candidate_indicators",
                       "standard_window", "answer_format", "schema_version", "alert_time"})
_FORBIDDEN_PARTS = {"_staging", "answers", "raw"}
_POD_SUFFIX = re.compile(r"(-[a-z0-9]{6,10})?-[a-z0-9]{5}$")
_OK_TEXT = {"", "ok", "unset", "status_code_unset", "status_code_ok", "nan", "none"}


def _to_datetime(v: float) -> datetime:
    """Mốc unix → UTC; đoán đơn vị theo độ lớn (s, ms, µs, ns) vì các file RCAEval không cùng đơn vị."""
    v = float(v)
    for limit, div in ((1e17, 1e9), (1e14, 1e6), (1e11, 1e3)):
        if abs(v) >= limit:
            v /= div
            break
    return datetime.fromtimestamp(v, UTC)


def _num(s: str | None) -> float | None:
    """Ô CSV → số; ô trống / NaN / chữ → None."""
    try:
        v = float(s) if s not in (None, "") else None
    except ValueError:
        return None
    return v if v is not None and math.isfinite(v) else None


def _service_of(name: str, known: set[str]) -> str:
    """Tên container / pod / service → tên service ứng viên (bỏ hậu tố pod `-<hash>-<id>`, `-db`); lạ thì giữ."""
    name = name.strip()
    base = _POD_SUFFIX.sub("", name)
    for cand in (name, base, name.removesuffix("-db"), base.removesuffix("-db")):
        if cand in known:
            return cand
    return name


def _is_error(code: str) -> bool:
    """statusCode của span → lỗi? (CHƯA XÁC NHẬN bảng mã trên dữ liệu thật)

    0 và 1 là OK (gRPC OK; OTel UNSET / OK), 2–16 là lỗi (gRPC lỗi; OTel ERROR = 2), HTTP ≥ 400 là lỗi,
    2xx / 3xx là OK; chữ có 'error' là lỗi."""
    c = (code or "").strip().lower()
    if c in _OK_TEXT:
        return False
    v = _num(c)
    if v is None:
        return "error" in c
    return 2 <= v <= 16 or v >= 400


@dataclass(frozen=True)
class _Span:
    trace_id: str
    span_id: str
    parent_id: str
    service: str
    operation: str
    start: datetime
    duration_ms: float
    error: bool


class ReplayDataSource:
    """DataSource đọc một case đề mù RCAEval. Đọc lười: mỗi file chỉ đọc ở lần gọi đầu."""

    name = "replay"

    def __init__(self, case_dir: Path, task: dict, *, before: timedelta = REPLAY_BEFORE,
                 after: timedelta = REPLAY_AFTER):
        _check_blind(case_dir, task)
        self._dir = case_dir
        self.case_id: str = str(task["case_id"])
        self.dataset: str = str(task.get("dataset", ""))
        self.alert_time: datetime = _to_datetime(task["alert_time"])
        self._known = {str(s) for s in task.get("candidate_services", [])}
        self._names: dict[str, str] = {}
        self._before, self._after = before, after

    @classmethod
    def load(cls, case_dir: str | Path, *, before: timedelta = REPLAY_BEFORE,
             after: timedelta = REPLAY_AFTER) -> ReplayDataSource:
        """Mở một case đề mù (thư mục dưới `blind/`, task.json chỉ có khóa trong TASK_KEYS, có metrics.csv)."""
        case_dir = Path(case_dir)
        task = json.loads((case_dir / "task.json").read_text(encoding="utf-8-sig"))
        return cls(case_dir, task, before=before, after=after)

    # ---------- đọc file ----------

    def _svc(self, name: str) -> str:
        if name not in self._names:
            self._names[name] = _service_of(name, self._known)
        return self._names[name]

    def _rows(self, name: str) -> Iterator[dict[str, str]]:
        """Từng dòng CSV; tiêu đề lặp thì giữ cột ĐẦU (DictReader giữ cột cuối: sai ở metrics RE1-OB lặp `time`)."""
        path = self._dir / name
        if not path.exists():
            return
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            index: dict[str, int] = {}
            for i, col in enumerate(next(reader, [])):
                index.setdefault(col, i)
            for cells in reader:
                if cells:
                    yield {col: cells[i] if i < len(cells) else "" for col, i in index.items()}

    @cached_property
    def _columns(self) -> dict[tuple[str, str], list[Sample]]:
        """metrics.csv → {(service, indicator): mẫu đã sort}; bỏ ô trống / NaN."""
        out: dict[tuple[str, str], list[Sample]] = defaultdict(list)
        for row in self._rows("metrics.csv"):
            t = _num(row.get("time"))
            if t is None:
                continue
            ts = _to_datetime(t)
            for col, raw in row.items():
                if col == "time" or not col or "_" not in col:
                    continue
                v = _num(raw)
                if v is None:
                    continue
                svc, ind = col.rsplit("_", 1)
                out[(self._svc(svc), ind)].append(Sample(ts, v))
        if not out:
            raise ValueError(f"{self._dir}: metrics.csv trống hoặc thiếu cột time")
        return {k: sorted(v, key=lambda s: s.ts) for k, v in out.items()}

    @cached_property
    def _step_s(self) -> float:
        stamps = sorted({s.ts for samples in self._columns.values() for s in samples})
        diffs = [(b - a).total_seconds() for a, b in zip(stamps, stamps[1:], strict=False) if b > a]
        return statistics.median(diffs) if diffs else DEFAULT_STEP_S

    @cached_property
    def _spans(self) -> list[_Span]:
        spans = []
        for r in self._rows("traces.csv"):
            t = _num(r.get("startTimeMillis")) or _num(r.get("time"))
            if t is None or not r.get("spanID"):
                continue
            spans.append(_Span(
                trace_id=r.get("traceID", ""), span_id=r["spanID"], parent_id=r.get("parentSpanID") or "",
                service=self._svc(r.get("serviceName", "")),
                operation=r.get("operationName") or r.get("methodName") or "",
                start=_to_datetime(t), duration_ms=(_num(r.get("duration")) or 0.0) * DURATION_TO_MS,
                error=_is_error(r.get("statusCode", "")),
            ))
        return spans

    @cached_property
    def _logs(self) -> list[tuple[datetime, LogLine]]:
        out = []
        for r in self._rows("logs.csv"):
            t = _num(r.get("time")) or _num(r.get("timestamp"))
            if t is None:
                continue
            pod = r.get("container_name", "")
            out.append((_to_datetime(t), LogLine(service=self._svc(pod), pod=pod, line=r.get("message", ""))))
        return sorted(out, key=lambda x: x[0])

    # ---------- Protocol ----------

    def window(self) -> TimeWindow:
        start, end = self.alert_time - self._before, self.alert_time + self._after
        stamps = [s.ts for samples in self._columns.values() for s in samples]
        clipped = (max(start, min(stamps)), min(end, max(stamps)))
        if clipped[1] > clipped[0]:
            start, end = clipped
        return TimeWindow(start, end)

    def _series(self, window: TimeWindow, services: list[str] | None, rename) -> list[MetricSeries]:
        out = []
        for (svc, ind), samples in sorted(self._columns.items()):
            signal = rename(ind)
            if signal is None or (services is not None and svc not in services):
                continue
            inside = [s for s in samples if window.start <= s.ts <= window.end]
            if inside:
                out.append(MetricSeries(svc, signal, inside))
        return out

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        latency = self._series(window, services,
                               lambda ind: "latency_p99_seconds" if ind in ("latency", "latency-90") else None)
        return latency + self._trace_signals(window, services)

    def resources(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._series(window, services,
                            lambda ind: None if ind.startswith("latency") else _RESOURCE_NAMES.get(ind, ind))

    def _trace_signals(self, window: TimeWindow, services: list[str] | None) -> list[MetricSeries]:
        """Bucket [start + i·step, start + (i+1)·step), chỉ các bucket đủ step nằm trọn trong cửa sổ."""
        step = max(self._step_s, MIN_TRACE_BUCKET_S)
        origin = window.start.timestamp()
        n_full = math.floor((window.end.timestamp() - origin) / step + 1e-9)
        total: dict[str, list[int]] = {}
        failed: dict[str, list[int]] = {}
        for sp in self._spans:
            if services is not None and sp.service not in services:
                continue
            i = math.floor((sp.start.timestamp() - origin) / step)
            if not 0 <= i < n_full:
                continue
            total.setdefault(sp.service, [0] * n_full)[i] += 1
            failed.setdefault(sp.service, [0] * n_full)[i] += sp.error
        ts = [datetime.fromtimestamp(origin + i * step, UTC) for i in range(n_full)]
        out = []
        for svc in sorted(total):
            tot, bad = total[svc], failed[svc]
            out.append(MetricSeries(svc, "error_ratio", [Sample(ts[i], bad[i] / tot[i]) for i in range(n_full) if tot[i]]))
            out.append(MetricSeries(svc, "request_rate", [Sample(ts[i], tot[i] / step) for i in range(n_full)]))
        return out

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        svc_of = {(sp.trace_id, sp.span_id): sp.service for sp in self._spans}
        req: dict[tuple[str, str], int] = defaultdict(int)
        bad: dict[tuple[str, str], int] = defaultdict(int)
        for sp in self._spans:
            parent = svc_of.get((sp.trace_id, sp.parent_id))
            if parent is None or parent == sp.service or not (window.start <= sp.start <= window.end):
                continue
            req[(parent, sp.service)] += 1
            bad[(parent, sp.service)] += sp.error
        return [EdgeSample(c, s, float(n), float(bad[(c, s)])) for (c, s), n in sorted(req.items())]

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        lines = [ln for t, ln in self._logs if ln.service == service and window.start <= t <= window.end]
        return lines[-limit:] if limit > 0 else []

    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        """Trace có span của `service` trong cửa sổ, mới nhất trước (như Jaeger ở live), tối đa `limit`."""
        by_trace: dict[str, list[_Span]] = defaultdict(list)
        for sp in self._spans:
            if sp.service == service and window.start <= sp.start <= window.end:
                by_trace[sp.trace_id].append(sp)
        out = []
        for tid, spans in by_trace.items():
            main = max(spans, key=lambda s: s.duration_ms)
            out.append(TraceSummary(tid, service, main.operation, min(s.start for s in spans), main.duration_ms,
                                    any(s.error for s in spans)))
        out.sort(key=lambda t: (t.start, t.trace_id), reverse=True)
        return out[:limit]


def _check_blind(case_dir: Path, task: dict) -> None:
    """Chỉ chấp nhận đề mù: thư mục dưới `blind/` (không phải _staging / answers / raw), task.json đúng khóa."""
    parts = set(Path(case_dir).resolve().parts)
    if "blind" not in parts or parts & _FORBIDDEN_PARTS:
        raise ValueError(f"{case_dir}: chỉ đọc đề mù dưới blind/ (không đọc _staging / answers / raw)")
    if "inject_time" in task:
        raise ValueError(f"{case_dir}: task.json còn inject_time, không phải đề mù")
    extra = set(task) - TASK_KEYS
    if extra:
        raise ValueError(f"{case_dir}: task.json có khóa ngoài đề mù {sorted(extra)}")
    at = task.get("alert_time")
    if isinstance(at, bool) or not isinstance(at, int | float):
        raise ValueError(f"{case_dir}: task.json thiếu alert_time dạng số (unix)")
