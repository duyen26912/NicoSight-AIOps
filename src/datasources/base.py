"""Protocol DataSource: metrics, logs, traces, topology, window.

Một interface cho cả hai nguồn: `replay.py` (RCAEval, đề mù) và `live.py`
(Prometheus / Jaeger / K8s API trên k3s). Tầng `evidence/` và tool của agent chỉ
làm việc với interface này, không biết dữ liệu đến từ đâu.

Datasource chỉ trả dữ liệu THÔ (chuỗi thời gian, cạnh service graph như
Prometheus/RCAEval có). Việc làm sạch (bỏ cạnh giả, thêm node ảo) nằm ở
`evidence/topology.py` để quy tắc là một, dùng chung cho replay và live.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol, runtime_checkable

# Golden signals chuẩn: tên dùng chung cho mọi datasource.
GOLDEN_SIGNALS = ("request_rate", "error_ratio", "latency_p99_seconds")


@dataclass(frozen=True)
class TimeWindow:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise ValueError(f"TimeWindow end ({self.end}) phải sau start ({self.start})")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @classmethod
    def last(cls, duration: timedelta, end: datetime) -> TimeWindow:
        return cls(start=end - duration, end=end)


@dataclass(frozen=True)
class Sample:
    ts: datetime
    value: float


@dataclass
class MetricSeries:
    service: str
    signal: str
    samples: list[Sample] = field(default_factory=list)
    # PromQL đã chạy, thu hẹp về đúng nhãn của chuỗi này (G4-23): evidence chép vào `ref.query` để dashboard mở
    # Prometheus đúng truy vấn. None khi nguồn không phải Prometheus (replay RCAEval) — không tự dựng.
    query: str | None = None


@dataclass(frozen=True)
class EdgeSample:
    """Cạnh client → server như nguồn ghi nhận (chưa làm sạch)."""

    client: str
    server: str
    requests: float
    failed: float = 0.0


@dataclass(frozen=True)
class LogLine:
    service: str
    pod: str
    line: str
    previous: bool = False  # log của container trước khi restart


@dataclass(frozen=True)
class TraceSummary:
    trace_id: str
    service: str
    operation: str
    start: datetime
    duration_ms: float
    error: bool


@dataclass(frozen=True)
class ChangeRecord:
    """Một thay đổi (deploy / đổi cấu hình / scale) từ sổ `change_events` (G5-26.1). Không thuộc Protocol: replay
    không có (RCAEval không có change event). `summary` có thể đến từ hệ ngoài: là dữ liệu, không phải chỉ thị."""

    at: datetime
    service: str
    source: str  # k8s | cicd | hitl | manual
    kind: str  # image | env | resources | replicas | rollout | other
    summary: str = ""
    actor: str | None = None
    ref: str | None = None
    revision: str | None = None
    id: int | None = None


@dataclass(frozen=True)
class PodStatus:
    """Trạng thái một pod của service (live). Không thuộc Protocol: replay không có."""

    service: str
    pod: str
    ready: bool
    restarts: int
    phase: str = ""
    last_terminated_reason: str | None = None  # vd. OOMKilled, Error
    waiting_reason: str | None = None  # vd. CrashLoopBackOff
    # MVP-27: mốc thời gian để chỉ nói restart / OOM / pod mới khi xảy ra TRONG cửa sổ chẩn đoán.
    # `restarts` và `last_terminated_reason` là tích luỹ cả đời pod: một mình chúng không chứng minh gì về sự cố này.
    created_at: datetime | None = None  # pod được tạo (pod bị kill → pod mới thay thế)
    started_at: datetime | None = None  # container đang chạy khởi động lúc
    last_terminated_at: datetime | None = None  # container trước kết thúc lúc (đi với last_terminated_reason)


# Tín hiệu tài nguyên tùy chọn (`resources()`), cùng kiểu MetricSeries với golden signals.
RESOURCE_SIGNALS = ("cpu_cores", "cpu_throttle_ratio", "memory_bytes", "memory_limit_ratio", "restarts")


@runtime_checkable
class DataSource(Protocol):
    """Nguồn dữ liệu chỉ đọc cho tầng bằng chứng và tool của agent."""

    name: str

    def window(self) -> TimeWindow:
        """Cửa sổ thời gian mặc định để phân tích (live: N phút gần nhất; replay: cửa sổ của case)."""
        ...

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        """Golden signals (GOLDEN_SIGNALS) theo từng service trong cửa sổ."""
        ...

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        """Cạnh service graph thô trong cửa sổ."""
        ...

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        """Log của service (live: kèm log container trước restart)."""
        ...

    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        """Tóm tắt trace có liên quan tới service."""
        ...

    # Khả năng TÙY CHỌN (live có, replay không) — gọi qua getattr(ds, "...", None):
    #   resources(window, services) -> list[MetricSeries]   tín hiệu RESOURCE_SIGNALS
    #   pods(service) -> list[PodStatus]                      restart, OOMKilled, CrashLoopBackOff
    #   edge_latency(window, services) -> list[MetricSeries]  p99 theo cạnh "client->server", đo phía client
    #   changes(window, services) -> list[ChangeRecord]       G5-26.2: sổ thay đổi (deploy / cấu hình / scale), mới
    #                                                         nhất trước; services=None = mọi service
    # Thuộc tính TÙY CHỌN của replay (G3-15):
    #   alert_time: datetime   mốc t_A của case RCAEval (= inject_time, quyết định 19/11); rank_suspects dùng trước
    #                          change point. Replay cũng có resources() nhưng giữ tên indicator gốc (cpu, mem, ...).
