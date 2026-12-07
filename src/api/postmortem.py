"""Post-mortem của incident (G5-03, PRD F8, §8.3). Logic ở `services/postmortem.py`.

Đọc: SRE và Team Lead. Lưu: chỉ SRE; `PostMortemService.save` ghi audit `postmortem.save` cho mọi kết quả của nó, còn
request bị chặn trước service (401 chưa đăng nhập, 422 body sai) do `audited_route` ghi (INV-3).

Lỗi: 401 UNAUTHENTICATED · 403 ROLE_FORBIDDEN (Team Lead lưu) · 404 NOT_FOUND · 409 INCIDENT_NOT_ENDED (incident chưa
ở resolved / failed / rejected / expired) · 409 POSTMORTEM_CONFLICT (`base_revision` cũ, có người vừa lưu) ·
422 VALIDATION_ERROR (thiếu phần, phần quá 20.000 ký tự, trường lạ, `memory` sai dạng) · 422 KNOWLEDGE_LEAK (đánh dấu
dùng làm kinh nghiệm cho agent một post-mortem nhắc case RCAEval ngoài Train / `inject_time`; G5-29.1) ·
409 POSTMORTEM_CLOSED (G6-9: Team Lead đã đóng review, phải mở lại mới sửa được).

Review sau sự cố (G6-9, PRD v2.37): `POST /incidents/{id}/postmortem/review`, chỉ Team Lead (kiểm ở service), audit
`postmortem.review` cho mọi kết quả. PRD v2.39 thêm `waive` (đóng không cần post-mortem) / `require` (yêu cầu viết),
chỉ khi chưa có revision. Lỗi: 401 · 403 ROLE_FORBIDDEN · 404 · 409 INCIDENT_NOT_ENDED / POSTMORTEM_NOT_SAVED /
REVIEW_CONFLICT / INVALID_REVIEW_TRANSITION · 422 VALIDATION_ERROR (thiếu lý do khi không phải `close`, lý do > 2000
ký tự, trường lạ).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.models.auth import User
from src.models.postmortem import PostMortem, PostMortemUpdate, ReviewRequest
from src.services.postmortem import (
    ACTION_REVIEW,
    ACTION_SAVE,
    PostMortemError,
    PostMortemService,
    get_postmortem_service,
)

AUDITED_ACTIONS = {"save_postmortem": ACTION_SAVE, "review_postmortem": ACTION_REVIEW}
router = APIRouter(prefix="/incidents", tags=["postmortem"], route_class=audited_route(AUDITED_ACTIONS))


async def _call(fn, *args):
    try:
        return await run_in_threadpool(fn, *args)
    except PostMortemError as e:
        err = ApiError(e.status, e.code, e.message)
        err.audited = e.audited
        raise err from e


@router.get("/{incident_id}/postmortem", response_model=PostMortem, responses=error_responses(401, 404, 409))
async def get_postmortem(
    incident_id: str, user: User = Depends(current_user), svc: PostMortemService = Depends(get_postmortem_service)
) -> PostMortem:
    """Bản đã lưu mới nhất, hoặc bản nháp tự sinh (`status="draft"`, `revision=0`) nếu chưa ai lưu."""
    return await _call(svc.get, incident_id)


@router.put("/{incident_id}/postmortem", response_model=PostMortem, responses=error_responses(401, 403, 404, 409, 422))
async def save_postmortem(
    incident_id: str,
    body: PostMortemUpdate,
    user: User = Depends(current_user),
    svc: PostMortemService = Depends(get_postmortem_service),
) -> PostMortem:
    """Chỉ SRE: lưu 4 phần thành revision mới. `base_revision` phải bằng `revision` hiện tại, không thì 409."""
    return await _call(svc.save, incident_id, body, user.username, user.role)


@router.post("/{incident_id}/postmortem/review", response_model=PostMortem,
             responses=error_responses(401, 403, 404, 409, 422))
async def review_postmortem(
    incident_id: str,
    body: ReviewRequest,
    user: User = Depends(current_user),
    svc: PostMortemService = Depends(get_postmortem_service),
) -> PostMortem:
    """Chỉ Team Lead: `close` (đã có revision; lý do tùy chọn), `return` / `reopen` (bắt buộc `reason`); v2.39:
    `waive` / `require` khi chưa có revision (`revision` = 0, bắt buộc `reason`). `revision` = revision đang xem;
    lệch bản mới nhất → 409 `REVIEW_CONFLICT`. Trả post-mortem kèm `review_status` mới và lịch sử review."""
    return await _call(svc.review, incident_id, body, user.username, user.role)
