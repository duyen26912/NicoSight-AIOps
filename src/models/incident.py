"""Alert, Incident, TimelineEvent.

Mọi nguồn alert (Alertmanager, PagerDuty Events API v2, và detector bất thường nền
`services/anomaly_monitor.py` của G4-01, source `anomaly`) được chuẩn hóa về `Alert`
trước khi vào `services/incident_service.py`, nên phần gom incident không cần biết
alert đến từ đâu.

`Incident.status` là vòng đời 9 trạng thái của PRD (Hình 2, contract MVP-02):

    new ──▶ diagnosing ──▶ awaiting_approval ──approve──▶ executing ──▶ resolved
                 │                 ├──reject──▶ rejected          └──▶ failed
                 └──▶ uncertain    └──quá 15 phút──▶ expired

- `IncidentService` đặt `new` khi mở và `resolved` khi mọi alert đã resolved; các bước giữa
  do pipeline chẩn đoán (MVP-04) và HITL (MVP-06/07) đặt.
- Incident còn nhận alert mới (gom) khi chưa `resolved`, kể cả lúc rejected/expired/failed:
  lỗi vẫn còn đó, không được tách thành incident thứ hai.
"""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from src.models.proposal import Proposal
from src.models.rca import Confidence, RCAResult

AlertSource = Literal["alertmanager", "pagerduty", "anomaly"]
AlertStatus = Literal["firing", "resolved"]
Severity = Literal["critical", "error", "warning", "info"]
IncidentStatus = Literal[
    "new", "diagnosing", "uncertain", "awaiting_approval", "executing", "resolved", "rejected", "expired", "failed"
]
CLOSED_STATUSES: frozenset[str] = frozenset({"resolved"})


def utcnow() -> datetime:
    return datetime.now(UTC)


class Alert(BaseModel):
    """Một alert đã chuẩn hóa. Khóa khử trùng là (source, dedup_key)."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    source: AlertSource
    dedup_key: str = Field(..., description="Alertmanager: fingerprint; PagerDuty: dedup_key; anomaly: <service>:<signal>")
    status: AlertStatus = "firing"
    acknowledged: bool = False
    service: str | None = Field(default=None, description="Service bị ảnh hưởng (tên Deployment trong namespace của app)")
    name: str = Field(..., description="alertname (Alertmanager) hoặc summary rút gọn (PagerDuty)")
    severity: Severity = "warning"
    signal: str | None = Field(default=None, description="errors | latency | traffic | saturation ...")
    summary: str = ""
    starts_at: datetime = Field(default_factory=utcnow)
    ends_at: datetime | None = None
    received_at: datetime = Field(default_factory=utcnow)
    labels: dict[str, str] = Field(default_factory=dict)
    incident_id: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.dedup_key)


class TimelineEvent(BaseModel):
    at: datetime = Field(default_factory=utcnow)
    kind: str = Field(..., description="alert_firing | alert_resolved | alert_acknowledged | incident_opened | incident_resolved | diagnosis_started | rca_completed | diagnosis_finished | proposal_submitted | proposal_approved | proposal_rejected | execution_finished")
    message: str
    alert_id: str | None = None


class Incident(BaseModel):
    id: str = Field(default_factory=lambda: "inc-" + uuid4().hex[:10])
    status: IncidentStatus = "new"
    severity: Severity = "warning"
    services: list[str] = Field(default_factory=list, description="Service có alert, theo thứ tự xuất hiện")
    root_cause: str | None = Field(default=None, description="Sao từ rca.root_cause để màn danh sách không cần tải chi tiết")
    confidence: Confidence | None = Field(default=None, description="Sao từ rca.confidence; None khi chưa chẩn đoán xong")
    alert_ids: list[str] = Field(default_factory=list)
    opened_at: datetime = Field(default_factory=utcnow)
    last_alert_at: datetime = Field(default_factory=utcnow)
    resolved_at: datetime | None = None
    timeline: list[TimelineEvent] = Field(default_factory=list)

    @property
    def is_open(self) -> bool:
        """Còn nhận alert mới để gom."""
        return self.status not in CLOSED_STATUSES


class IncidentDetail(Incident):
    """GET /incidents/{id}: incident kèm alert đã gom, kết quả chẩn đoán và các đề xuất."""

    alerts: list[Alert] = Field(default_factory=list)
    rca: RCAResult | None = Field(default=None, description="None khi đang new/diagnosing")
    proposals: list[Proposal] = Field(default_factory=list, description="Mới nhất trước")


class DiagnoseAccepted(BaseModel):
    """202 của POST /incidents/{id}/diagnose: chẩn đoán chạy nền, dashboard poll GET /incidents/{id}."""

    incident_id: str
    status: IncidentStatus
