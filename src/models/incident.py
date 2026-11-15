"""Alert, Incident, TimelineEvent.

Mọi nguồn alert (Alertmanager, PagerDuty Events API v2) được chuẩn hóa về `Alert`
trước khi vào `services/incident_service.py`, nên phần gom incident không cần biết
alert đến từ đâu.

Bản tối thiểu cho US01 (S1/S5). S2 (engine gom) và S3 (API nhận alert) mở rộng
tiếp: lưu DB, timeline đầy đủ, trạng thái acknowledged/diagnosing...
"""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

AlertSource = Literal["alertmanager", "pagerduty"]
AlertStatus = Literal["firing", "resolved"]
Severity = Literal["critical", "error", "warning", "info"]


def utcnow() -> datetime:
    return datetime.now(UTC)


class Alert(BaseModel):
    """Một alert đã chuẩn hóa. Khóa khử trùng là (source, dedup_key)."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    source: AlertSource
    dedup_key: str = Field(..., description="Alertmanager: fingerprint; PagerDuty: dedup_key")
    status: AlertStatus = "firing"
    acknowledged: bool = False
    service: str | None = Field(default=None, description="Service bị ảnh hưởng (tên Deployment trong boutique)")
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
    kind: str = Field(..., description="alert_firing | alert_resolved | alert_acknowledged | incident_opened | incident_resolved")
    message: str
    alert_id: str | None = None


class Incident(BaseModel):
    id: str = Field(default_factory=lambda: "inc-" + uuid4().hex[:10])
    status: Literal["open", "resolved"] = "open"
    severity: Severity = "warning"
    services: list[str] = Field(default_factory=list, description="Service có alert, theo thứ tự xuất hiện")
    alert_ids: list[str] = Field(default_factory=list)
    opened_at: datetime = Field(default_factory=utcnow)
    last_alert_at: datetime = Field(default_factory=utcnow)
    resolved_at: datetime | None = None
    timeline: list[TimelineEvent] = Field(default_factory=list)


class IncidentDetail(Incident):
    """Incident kèm danh sách alert, trả cho GET /incidents/{id}."""

    alerts: list[Alert] = Field(default_factory=list)
