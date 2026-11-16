"""Đề xuất: tạo, xem, submit, approve, reject (MVP-06; executor MVP-07).

Quyết định (allowlist, RBAC, SoD, hết hạn, dry-run) nằm ở `src/hitl/` — route chỉ lấy user rồi gọi
`ProposalService`. Service tự ghi audit cho mọi kết quả (kể cả bị chặn). Lỗi xảy ra TRƯỚC service
(chưa đăng nhập 401, body sai 422) được `AuditedRoute` ghi audit, nên mọi lần gọi hành động đều có
đúng 1 bản ghi. Mọi endpoint trả nguyên `Proposal` sau thao tác để dashboard thay object đang hiển thị.

Lỗi (dạng `{"error": {"code", "message"}}`, xem `api/errors.py`):
- 403 ROLE_FORBIDDEN: SRE approve/reject, Team Lead create/submit.
- 403 SELF_APPROVAL_FORBIDDEN: người duyệt là requester.
- 403 ACTION_NOT_ALLOWED: ngoài allowlist / namespace boutique / target không hợp lệ.
- 404 NOT_FOUND: incident / đề xuất không tồn tại.
- 409 INVALID_STATE: submit khi không ở draft/expired hoặc dry-run chưa đạt; approve/reject khi không pending.
- 410 PROPOSAL_EXPIRED: quá 15 phút kể từ submit.
- 422 VALIDATION_ERROR: body sai (vd. reject thiếu lý do).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.deps import current_user
from src.api.errors import DEFAULT_CODES, ApiError, error_responses
from src.hitl.audit import get_audit_log
from src.hitl.proposals import ProposalError, ProposalService, get_proposal_service
from src.models.auth import User
from src.models.proposal import ApproveRequest, Proposal, ProposalCreate, RejectRequest
from src.services import auth

# Tên hàm route → action trong audit. Route đọc (GET) không ghi audit.
AUDITED_ACTIONS = {
    "create_proposal": "proposal.create",
    "submit_proposal": "proposal.submit",
    "approve_proposal": "proposal.approve",
    "reject_proposal": "proposal.reject",
}


class AuditedRoute(APIRoute):
    """Ghi audit cho lần gọi bị chặn trước khi tới service (401 từ `current_user`, 422 validate body)."""

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()
        action = AUDITED_ACTIONS.get(self.name)
        if action is None:
            return handler

        async def audited(request: Request) -> Response:
            try:
                return await handler(request)
            except (RequestValidationError, StarletteHTTPException) as exc:
                if not getattr(exc, "audited", False):
                    _audit_rejected(request, action, exc)
                raise

        return audited


def _audit_rejected(request: Request, action: str, exc: Exception) -> None:
    user = auth.verify_session(request.cookies.get(auth.SESSION_COOKIE))
    if isinstance(exc, RequestValidationError):
        status, code = 422, "VALIDATION_ERROR"
        message = "; ".join(f"{'.'.join(map(str, e.get('loc', ())))}: {e.get('msg', '')}" for e in exc.errors())
    else:
        status = exc.status_code
        code = getattr(exc, "code", None) or DEFAULT_CODES.get(status, f"HTTP_{status}")
        message = str(exc.detail)
    params = request.path_params
    get_audit_log().append(
        user.username if user else "anonymous",
        action,
        params.get("proposal_id") or params.get("incident_id"),
        "blocked",
        {"code": code, "status": status, "message": message[:300]},
        role=user.role if user else None,
    )


def _api_error(e: ProposalError) -> ApiError:
    err = ApiError(e.status, e.code, e.message)
    err.audited = True  # service đã ghi audit
    return err


router = APIRouter(tags=["proposals"], route_class=AuditedRoute)


@router.post(
    "/incidents/{incident_id}/proposals",
    status_code=201,
    response_model=Proposal,
    responses=error_responses(401, 403, 404, 409, 422),
)
async def create_proposal(
    incident_id: str,
    body: ProposalCreate,
    user: User = Depends(current_user),
    svc: ProposalService = Depends(get_proposal_service),
) -> Proposal:
    """SRE tự tạo đề xuất (agent tạo qua `ProposalService.create(actor="agent")`). Trả `draft` kèm dry-run và rollback."""
    try:
        return await run_in_threadpool(svc.create, incident_id, body, user.username, user.role)
    except ProposalError as e:
        raise _api_error(e) from e


@router.get("/proposals/{proposal_id}", response_model=Proposal, responses=error_responses(401, 404))
def get_proposal(
    proposal_id: str, user: User = Depends(current_user), svc: ProposalService = Depends(get_proposal_service)
) -> Proposal:
    p = svc.get(proposal_id)
    if p is None:
        raise ApiError(404, "NOT_FOUND", "Đề xuất không tồn tại")
    return p


@router.post("/proposals/{proposal_id}/submit", response_model=Proposal, responses=error_responses(401, 403, 404, 409))
def submit_proposal(
    proposal_id: str, user: User = Depends(current_user), svc: ProposalService = Depends(get_proposal_service)
) -> Proposal:
    """SRE gửi duyệt: draft/expired → pending, người gọi thành requester, `expires_at` = now + 15 phút."""
    try:
        return svc.submit(proposal_id, user.username, user.role)
    except ProposalError as e:
        raise _api_error(e) from e


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=Proposal,
    responses=error_responses(401, 403, 404, 409, 410, 422),
)
async def approve_proposal(
    proposal_id: str,
    body: ApproveRequest | None = None,
    user: User = Depends(current_user),
    svc: ProposalService = Depends(get_proposal_service),
) -> Proposal:
    """Team Lead ≠ requester. Kiểm lại policy + dry-run rồi thực thi nền: trả `executing` (kết quả cuối qua GET).

    Dry-run lại thất bại → `escalated`, không chạy gì.
    """
    comment = body.comment if body else None
    try:
        return await run_in_threadpool(svc.approve, proposal_id, user.username, user.role, comment)
    except ProposalError as e:
        raise _api_error(e) from e


@router.post(
    "/proposals/{proposal_id}/reject", response_model=Proposal, responses=error_responses(401, 403, 404, 409, 410, 422)
)
def reject_proposal(
    proposal_id: str,
    body: RejectRequest,
    user: User = Depends(current_user),
    svc: ProposalService = Depends(get_proposal_service),
) -> Proposal:
    """Team Lead từ chối, `reason` bắt buộc. pending → rejected."""
    try:
        return svc.reject(proposal_id, user.username, user.role, body.reason)
    except ProposalError as e:
        raise _api_error(e) from e
