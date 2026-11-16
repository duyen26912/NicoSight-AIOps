"""Đề xuất khắc phục (proposal) — contract MVP-02, hiện thực ở MVP-06 (API/policy) và MVP-07 (executor).

Vòng đời (PRD §8.3, F4/F5):

    draft ──submit (SRE, thành requester)──▶ pending ──approve (Team Lead ≠ requester)──▶ executing
      │                                         │                                          ├─▶ executed
      │                                         ├──reject (Team Lead, bắt buộc lý do)──▶ rejected
      │                                         └──quá 15 phút──▶ expired               ├─▶ rolled_back (lỗi → đã hoàn tác)
      │                                                                                  └─▶ escalated  (lỗi, cần người xử lý)

- Agent (MVP-04) tạo proposal ở trạng thái `draft` với `created_by="agent"`; SRE cũng có thể tự tạo.
- Allowlist MVP: `rollout_restart`, `scale` (1–3 replica), chỉ namespace `boutique`. Kiểm bằng code ở `src/hitl/`,
  không bao giờ bằng LLM; AI không bao giờ approve.
- Approve trả về ngay với `status="executing"`; theo dõi rollout chạy nền, dashboard poll lại để thấy kết quả.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

ProposalAction = Literal["rollout_restart", "scale"]
ProposalStatus = Literal["draft", "pending", "executing", "executed", "rejected", "expired", "rolled_back", "escalated"]
CheckOutcome = Literal["pass", "fail"]

ALLOWED_NAMESPACE = "boutique"
SCALE_MIN, SCALE_MAX = 1, 3
APPROVAL_TTL_MINUTES = 15


def utcnow() -> datetime:
    return datetime.now(UTC)


class DryRunResult(BaseModel):
    """Kết quả `--dry-run=server` (patch với dryRun=All)."""

    ok: bool
    output: str = Field(default="", description="Thông điệp từ API server, vd. 'deployment.apps/paymentservice restarted (server dry run)'")


class Recheck(BaseModel):
    """Kiểm tra lại ngay trước khi thực thi (lúc approve)."""

    policy: CheckOutcome
    dry_run: CheckOutcome


class BlastRadius(BaseModel):
    """Phạm vi ảnh hưởng (P1, có thể để trống ở MVP)."""

    services: list[str] = Field(default_factory=list, description="Service phía caller bị ảnh hưởng theo topology")
    pods: int = Field(default=0, ge=0)


class ProposalCreate(BaseModel):
    """Body của POST /incidents/{id}/proposals."""

    action: ProposalAction
    target: str = Field(..., min_length=1, description="Tên Deployment trong namespace boutique, vd. paymentservice")
    replicas: int | None = Field(default=None, description="Bắt buộc với scale (1–3); để trống với rollout_restart")

    @model_validator(mode="after")
    def _replicas_match_action(self) -> ProposalCreate:
        if self.action == "scale":
            if self.replicas is None or not SCALE_MIN <= self.replicas <= SCALE_MAX:
                raise ValueError(f"scale cần replicas trong [{SCALE_MIN}, {SCALE_MAX}]")
        elif self.replicas is not None:
            raise ValueError("rollout_restart không nhận replicas")
        return self


class ApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=500)


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=1000, description="Bắt buộc; được lưu vào memory (RAG) để agent học")


class Proposal(ProposalCreate):
    """Một đề xuất, trả về cho mọi endpoint /proposals (FE thay nguyên object sau mỗi thao tác)."""

    id: str = Field(default_factory=lambda: "p_" + uuid4().hex[:8])
    incident_id: str
    namespace: Literal["boutique"] = ALLOWED_NAMESPACE
    status: ProposalStatus = "draft"
    created_by: str = Field(..., description="'agent' hoặc username của SRE tự tạo")
    rationale: str = Field(default="", max_length=2000, description="Vì sao đề xuất (lấy từ kết luận RCA)")
    previous_replicas: int | None = Field(default=None, description="Số replica trước khi scale, dùng để rollback")
    dry_run: DryRunResult | None = None
    rollback: str = Field(default="", description="Kế hoạch hoàn tác, đọc được cho người duyệt")
    blast_radius: BlastRadius | None = None
    requester: str | None = Field(default=None, description="SRE đã submit")
    approver: str | None = Field(default=None, description="Team Lead đã approve hoặc reject")
    comment: str | None = None
    reject_reason: str | None = None
    recheck: Recheck | None = None
    execution_output: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    submitted_at: datetime | None = None
    expires_at: datetime | None = Field(default=None, description="submitted_at + 15 phút; quá hạn → expired")
    decided_at: datetime | None = None
    finished_at: datetime | None = None
