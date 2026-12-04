"""Ghi / phát lại dữ liệu của một lần chẩn đoán live (MVP-22).

- `RecordingDataSource(inner)`: bọc datasource thật (live), trả nguyên kết quả và ghi lại mọi lời gọi
  (phương thức + tham số → kết quả). Chỉ đọc, giống datasource bên trong.
- `save_recording(...)`: ghi `<dir>/<incident_id>.json.gz` gồm các lời gọi, cửa sổ, alert đã gom và RCA lúc
  chạy live, để chạy lại `diagnose()` offline (`eval/live/regress.py`) mà không cần tiêm chaos lại.
- `RecordedDataSource.load(path)`: phát lại. Lời gọi khớp tham số trả đúng dữ liệu đã ghi; lời gọi chưa từng
  ghi (prompt mới hỏi service khác) trả rỗng và được đếm ở `misses` để report biết replay không trọn.

Recording chỉ chứa dữ liệu rca-reader đọc được (metrics, cạnh service graph, log, tóm tắt trace, trạng thái
pod): không có secret. Log ứng dụng có thể chứa dữ liệu demo của Online Boutique, không phải dữ liệu thật.
"""

from __future__ import annotations

import gzip
import json
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.datasources.base import (
    ChangeRecord,
    DataSource,
    EdgeSample,
    LogLine,
    MetricSeries,
    PodStatus,
    Sample,
    TimeWindow,
    TraceSummary,
)

FORMAT_VERSION = 1

# Phương thức được ghi. `resources` / `pods` / `changes` (G5-26.2) là khả năng tùy chọn (chỉ live có). Recording cũ
# không có `changes` → phát lại không có khả năng đó (prompt / tool như lúc ghi).
RECORDED_METHODS = ("metrics", "topology", "logs", "traces", "resources", "pods", "edge_latency", "edge_errors",
                    "changes")
_OPTIONAL = ("resources", "pods", "edge_latency", "edge_errors", "changes")


# ---------------- (de)serialize ----------------
def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _encode(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, TimeWindow):
        return {"start": obj.start.isoformat(), "end": obj.end.isoformat()}
    if hasattr(obj, "__dataclass_fields__"):
        return _encode(asdict(obj))
    if isinstance(obj, dict):
        return {k: _encode(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_encode(v) for v in obj]
    return obj


def _window(d: dict) -> TimeWindow:
    return TimeWindow(start=_dt(d["start"]), end=_dt(d["end"]))


def _series(d: dict) -> MetricSeries:
    return MetricSeries(
        service=d["service"], signal=d["signal"], samples=[Sample(ts=_dt(s["ts"]), value=s["value"]) for s in d["samples"]],
        query=d.get("query"),  # recording trước G4-23 không có
    )


_POD_TIMES = ("created_at", "started_at", "last_terminated_at")

_DECODERS = {
    "metrics": lambda items: [_series(d) for d in items],
    "resources": lambda items: [_series(d) for d in items],
    "edge_latency": lambda items: [_series(d) for d in items],
    "edge_errors": lambda items: [_series(d) for d in items],
    "topology": lambda items: [EdgeSample(**d) for d in items],
    "logs": lambda items: [LogLine(**d) for d in items],
    "traces": lambda items: [TraceSummary(**{**d, "start": _dt(d["start"])}) for d in items],
    # Recording cũ (trước MVP-27) không có các mốc thời gian → None.
    "pods": lambda items: [PodStatus(**{**d, **{k: _dt(d.get(k)) for k in _POD_TIMES}}) for d in items],
    "changes": lambda items: [ChangeRecord(**{**d, "at": _dt(d["at"])}) for d in items],
}


def call_key(method: str, **params: Any) -> str:
    """Khóa ổn định của một lời gọi: tên phương thức + tham số (services sắp xếp, cửa sổ dạng ISO)."""
    norm = {}
    for k, v in sorted(params.items()):
        if isinstance(v, TimeWindow):
            v = [v.start.isoformat(), v.end.isoformat()]
        elif k == "services" and v is not None:
            v = sorted(v)
        norm[k] = v
    return method + ":" + json.dumps(norm, sort_keys=True, ensure_ascii=False)


# ---------------- ghi ----------------
class RecordingDataSource:
    """Bọc datasource thật và ghi lại mọi lời gọi. An toàn khi investigator gọi song song từ nhiều thread."""

    def __init__(self, inner: DataSource):
        self.inner = inner
        self.name = f"recording({getattr(inner, 'name', type(inner).__name__)})"
        self.calls: dict[str, dict] = {}
        self._lock = threading.Lock()
        # Chỉ lộ khả năng tùy chọn khi datasource bên trong có (bên gọi dùng getattr(ds, "pods", None)).
        for opt in _OPTIONAL:
            if getattr(inner, opt, None) is None:
                setattr(self, opt, None)

    def _record(self, method: str, result: Any, **params: Any) -> Any:
        entry = {"method": method, "params": _encode(params), "result": _encode(result)}
        with self._lock:
            self.calls[call_key(method, **params)] = entry
        return result

    def window(self) -> TimeWindow:
        return self.inner.window()

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._record("metrics", self.inner.metrics(window, services), window=window, services=services)

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        return self._record("topology", self.inner.topology(window), window=window)

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        return self._record("logs", self.inner.logs(service, window, limit), service=service, window=window, limit=limit)

    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        return self._record(
            "traces", self.inner.traces(service, window, limit), service=service, window=window, limit=limit
        )

    def resources(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._record("resources", self.inner.resources(window, services), window=window, services=services)

    def pods(self, service: str) -> list[PodStatus]:
        return self._record("pods", self.inner.pods(service), service=service)

    def edge_latency(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._record("edge_latency", self.inner.edge_latency(window, services), window=window,
                            services=services)

    def edge_errors(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._record("edge_errors", self.inner.edge_errors(window, services), window=window, services=services)

    def changes(self, window: TimeWindow, services: list[str] | None = None) -> list[ChangeRecord]:
        return self._record("changes", self.inner.changes(window, services), window=window, services=services)


def save_recording(
    directory: str | Path,
    *,
    incident_id: str,
    window: TimeWindow,
    alerts: list,
    recorder: RecordingDataSource,
    rca: Any | None = None,
    meta: dict | None = None,
) -> Path:
    """Ghi recording ra `<directory>/<incident_id>.json.gz` (ghi đè lần chẩn đoán trước của cùng incident)."""
    path = Path(directory) / f"{incident_id}.json.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    with recorder._lock:
        calls = list(recorder.calls.values())
    doc = {
        "version": FORMAT_VERSION,
        "incident_id": incident_id,
        "window": _encode(window),
        "alerts": [a.model_dump(mode="json") for a in alerts],
        "calls": calls,
        "rca": rca.model_dump(mode="json") if rca is not None else None,
        "meta": meta or {},
    }
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    tmp.replace(path)
    return path


# ---------------- phát lại ----------------
class RecordedDataSource:
    """Phát lại một recording. Không gọi mạng; lời gọi chưa ghi trả rỗng và được đếm ở `misses`."""

    name = "recorded"

    def __init__(self, doc: dict):
        if doc.get("version") != FORMAT_VERSION:
            raise ValueError(f"recording version {doc.get('version')} không hỗ trợ (cần {FORMAT_VERSION})")
        self.doc = doc
        self.incident_id: str = doc["incident_id"]
        self._window = _window(doc["window"])
        self._calls: dict[str, Any] = {}
        for c in doc["calls"]:
            params = dict(c["params"])
            if "window" in params:
                params["window"] = _window(params["window"])
            self._calls[call_key(c["method"], **params)] = _DECODERS[c["method"]](c["result"])
        methods = {c["method"] for c in doc["calls"]}
        for opt in _OPTIONAL:
            if opt not in methods:
                setattr(self, opt, None)
        self.misses: list[str] = []
        self.hits = 0

    @classmethod
    def load(cls, path: str | Path) -> RecordedDataSource:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return cls(json.load(f))

    @property
    def alerts(self) -> list:
        from src.models.incident import Alert

        return [Alert.model_validate(a) for a in self.doc["alerts"]]

    @property
    def recorded_rca(self):
        from src.models.rca import RCAResult

        return RCAResult.model_validate(self.doc["rca"]) if self.doc.get("rca") else None

    def _get(self, method: str, **params: Any) -> list:
        key = call_key(method, **params)
        if key in self._calls:
            self.hits += 1
            return self._calls[key]
        self.misses.append(key)
        return []

    def window(self) -> TimeWindow:
        return self._window

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._get("metrics", window=window, services=services)

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        return self._get("topology", window=window)

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        return self._get("logs", service=service, window=window, limit=limit)

    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        return self._get("traces", service=service, window=window, limit=limit)

    def resources(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._get("resources", window=window, services=services)

    def pods(self, service: str) -> list[PodStatus]:
        return self._get("pods", service=service)

    def edge_latency(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._get("edge_latency", window=window, services=services)

    def edge_errors(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        return self._get("edge_errors", window=window, services=services)

    def changes(self, window: TimeWindow, services: list[str] | None = None) -> list[ChangeRecord]:
        return self._get("changes", window=window, services=services)
