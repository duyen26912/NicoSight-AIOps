"""Đề xuất: tạo, submit, approve, reject (contract MVP-02; hiện thực MVP-06, executor MVP-07).

Quyết định (allowlist, SoD, hết hạn, dry-run) nằm ở `src/hitl/`, route chỉ gọi vào và ghi audit.
Quyền (MVP-05) đã gắn ở chữ ký route: `user` là người gọi (requester / approver).
Mọi endpoint trả nguyên `Proposal` sau thao tác để dashboard thay object đang hiển thị.

Lỗi chốt cho MVP (dạng `{"error": {"code", "message"}}`, xem `api/errors.py`):
- 403 ROLE_FORBIDDEN: SRE gọi approve/reject, Team Lead gọi create/submit.
- 403 SELF_APPROVAL_FORBIDDEN: người approve là requester.
- 403 ACTION_NOT_ALLOWED: ngoài allowlist hoặc ngoài namespace boutique.
- 409 INVALID_STATE: submit khi không ở draft; approve/reject khi không ở pending.
- 410 PROPOSAL_EXPIRED: approve sau 15 phút kể từ submit.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.deps import current_user, require_role
from src.api.errors import error_responses, not_implemented
from src.models.auth import User
from src.models.proposal import ApproveRequest, Proposal, ProposalCreate, RejectRequest

router = APIRouter(tags=["proposals"])


@router.post(
    "/incidents/{incident_id}/proposals",
    status_code=201,
    response_model=Proposal,
    responses=error_responses(401, 403, 404, 409, 501),
)
def create_proposal(incident_id: str, body: ProposalCreate, user: User = Depends(require_role("sre"))) -> Proposal:
    """SRE tự tạo đề xuất (agent cũng tạo qua cùng logic). Trả `draft` kèm dry-run và kế hoạch rollback."""
    raise not_implemented("MVP-06")


@router.get("/proposals/{proposal_id}", response_model=Proposal, responses=error_responses(401, 404, 501))
def get_proposal(proposal_id: str, user: User = Depends(current_user)) -> Proposal:
    raise not_implemented("MVP-06")


@router.post(
    "/proposals/{proposal_id}/submit", response_model=Proposal, responses=error_responses(401, 403, 404, 409, 501)
)
def submit_proposal(proposal_id: str, user: User = Depends(require_role("sre"))) -> Proposal:
    """SRE gửi duyệt: draft → pending, người gọi thành requester, `expires_at` = now + 15 phút."""
    raise not_implemented("MVP-06")


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=Proposal,
    responses=error_responses(401, 403, 404, 409, 410, 501),
)
def approve_proposal(
    proposal_id: str, body: ApproveRequest | None = None, user: User = Depends(require_role("lead"))
) -> Proposal:
    """Team Lead ≠ requester. Kiểm lại policy + dry-run rồi thực thi: trả `executing` (kết quả cuối qua GET)."""
    raise not_implemented("MVP-06")


@router.post(
    "/proposals/{proposal_id}/reject", response_model=Proposal, responses=error_responses(401, 403, 404, 409, 501)
)
def reject_proposal(proposal_id: str, body: RejectRequest, user: User = Depends(require_role("lead"))) -> Proposal:
    """Team Lead từ chối, `reason` bắt buộc (lưu vào memory). pending → rejected."""
    raise not_implemented("MVP-06")
