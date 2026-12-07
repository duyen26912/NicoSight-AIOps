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
- G5-21: `commander` là Incident Commander (IC), 0 hoặc 1 người, chỉ role SRE. Nhận / chuyển qua
  `POST /incidents/{id}/commander` (`src/hitl/commander.py`); chỉ IC được gửi duyệt đề xuất, SRE gửi duyệt đầu
  tiên khi chưa có IC thì tự thành IC. Luật ở `src/hitl/policy.py`.
- G6-9: `review_status` (review post-mortem sau sự cố, `models/postmortem.py`) là trục riêng, chỉ có ở response
  `GET /incidents` và `GET /incidents/{id}` (`IncidentListItem`, `IncidentDetail`), tính lúc đọc. Nó KHÔNG nằm trên
  `Incident` để không bị ghi vào jsonb `incidents.data` (`IncidentRepository` dump `Incident`).
"""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from src.models.postmortem import ReviewStatus
from src.models.proposal import Proposal
from src.models.rca import Confidence, RCAResult

AlertSource = Literal["alertmanager", "pagerduty", "anomaly"]
AlertStatus = Literal["firing", "resolved"]
Severity = Literal["critical", "error", "warning", "info"]
# Mã SEV hiển thị (PRD 8.3, G5-37; SEV0 nặng nhất). Prompt RCA dùng mã này thay giá trị API: giá trị `error`
# dễ bị LLM đọc như alert về lỗi (signal errors) dù alert là latency.
SEVERITY_SEV: dict[str, str] = {"critical": "SEV0", "error": "SEV1", "warning": "SEV2", "info": "SEV3"}
SEV_SEVERITY: dict[str, str] = {v: k for k, v in SEVERITY_SEV.items()}
# G6-11: ý nghĩa từng mức + rule của nhóm (PRD 8.3), cho trợ lý chat trả lời "SEV0 là gì?". Khớp rule: test G6-11.
SEVERITY_MEANING: dict[str, tuple[str, str]] = {
    "critical": ("Người dùng thấy lỗi trên site", "FrontendHTTP5xxRateHigh, FrontendErrorBudgetBurn"),
    "error": ("Một service lỗi / chết, ảnh hưởng chức năng",
              "ServiceErrorRateHigh, ContainerOOMKilled, PodNotReady, "
              "ServiceLatencyP99High của frontend / checkoutservice (> 800 ms)"),
    "warning": ("Suy giảm, chưa hỏng",
                "ServiceLatencyP99High các service khác (> 250 ms), ServiceTrafficDrop, ContainerMemoryNearLimit, "
                "ContainerCPUThrottled, PodRestarting"),
    "info": ("Thông tin", "không rule nào của nhóm; rule mặc định của kube-prometheus-stack mức `info`"),
}


def sev_label(severity: str) -> str:
    """`critical` → `SEV0 (critical)`: mã dashboard hiện kèm giá trị API."""
    code = SEVERITY_SEV.get(severity)
    return f"{code} ({severity})" if code else severity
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
    generator_url: str | None = Field(
        default=None,
        description="Alertmanager generatorURL (G6-17): link Prometheus của rule, chứa biểu thức PromQL (g0.expr); "
        "host là địa chỉ nội bộ cluster, web chỉ lấy biểu thức",
    )
    incident_id: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.dedup_key)


class TimelineEvent(BaseModel):
    at: datetime = Field(default_factory=utcnow)
    kind: str = Field(..., description="alert_firing | alert_resolved | alert_acknowledged | incident_opened | incident_resolved | diagnosis_started | rca_completed | diagnosis_finished | proposal_submitted | proposal_approved | proposal_rejected | execution_finished | commander_assigned | commander_transferred | postmortem_saved | review_closed | review_returned | review_reopened | review_waived | review_required")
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
    commander: str | None = Field(
        default=None, description="Incident Commander (G5-21): username SRE chịu trách nhiệm; None = chưa có người nhận"
    )
    commander_since: datetime | None = Field(default=None, description="Lúc IC hiện tại nhận / được giao")
    timeline: list[TimelineEvent] = Field(default_factory=list)

    @property
    def is_open(self) -> bool:
        """Còn nhận alert mới để gom."""
        return self.status not in CLOSED_STATUSES


class IncidentListItem(Incident):
    """GET /incidents: incident kèm trạng thái review post-mortem (G6-9), tính lúc đọc, không lưu."""

    review_status: ReviewStatus | None = Field(
        default=None,
        description="not_ended | pending | not_required | in_review | changes_requested | closed (G6-9, v2.39); "
                    "null khi không tính được",
    )


class IncidentDetail(IncidentListItem):
    """GET /incidents/{id}: incident kèm alert đã gom, kết quả chẩn đoán và các đề xuất."""

    alerts: list[Alert] = Field(default_factory=list)
    rca: RCAResult | None = Field(default=None, description="None khi đang new/diagnosing")
    proposals: list[Proposal] = Field(default_factory=list, description="Mới nhất trước")


class CommanderRequest(BaseModel):
    """Body của POST /incidents/{id}/commander (G5-21).

    - `claim`: SRE nhận làm IC khi incident chưa có IC.
    - `transfer`: IC hiện tại giao cho SRE khác, hoặc Team Lead giao / gán lại; bắt buộc `to` và `reason`.
    """

    model_config = {"extra": "forbid"}

    action: Literal["claim", "transfer"]
    to: str | None = Field(default=None, min_length=1, max_length=64, description="Chỉ với transfer: username SRE nhận")
    reason: str | None = Field(default=None, max_length=500, description="Chỉ với transfer: lý do (≥ 3 ký tự)")

    @model_validator(mode="after")
    def _transfer_fields(self) -> "CommanderRequest":
        if self.action == "transfer":
            if not self.to:
                raise ValueError("transfer cần `to` (username SRE nhận IC)")
            if self.reason is None or len(self.reason.strip()) < 3:
                raise ValueError("transfer cần `reason` (≥ 3 ký tự)")
            self.reason = self.reason.strip()
        elif self.to is not None or self.reason is not None:
            raise ValueError("claim không nhận `to` / `reason`")
        return self


class DiagnoseAccepted(BaseModel):
    """202 của POST /incidents/{id}/diagnose: chẩn đoán chạy nền, dashboard poll GET /incidents/{id}."""

    incident_id: str
    status: IncidentStatus
