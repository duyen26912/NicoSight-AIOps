"""Incident: danh sách, chi tiết, chạy lại chẩn đoán (contract MVP-02).

List + chi tiết đọc từ `IncidentService` trong bộ nhớ (đã chạy). `rca` do pipeline MVP-04
(`services/diagnosis_pipeline.py`) điền, `proposals` do HITL MVP-06; chưa chẩn đoán xong thì `null` / `[]`.
Tạo proposal (`POST /incidents/{id}/proposals`) nằm ở `api/proposals.py`.

Quá trình chẩn đoán (G5-30): `GET /incidents/{id}/trace` — sổ bước `services/agent_trace.py`.

Bối cảnh (G5-22): `GET /incidents/{id}/context` — ảnh hưởng, thay đổi gần đây, độ phủ (`services/incident_context.py`).

Incident Commander (G5-21): `POST /incidents/{id}/commander` nhận (`claim`, SRE) hoặc chuyển (`transfer`, IC hiện tại /
Team Lead, bắt buộc lý do); luật ở `src/hitl/policy.py`, audit `incident.commander` cho mọi lần gọi kể cả bị chặn
(chặn trước service — 401, 422 — do `audited_route`). Lỗi: 403 ROLE_FORBIDDEN (Team Lead / agent nhận IC),
403 NOT_COMMANDER (SRE không phải IC chuyển), 404 NOT_FOUND, 409 COMMANDER_TAKEN (đã có IC), 409 INVALID_STATE
(đã là IC), 422 VALIDATION_ERROR (thiếu lý do, người nhận không phải SRE).

Review post-mortem (G6-9): list và chi tiết có thêm `review_status`, tính lúc đọc bằng một truy vấn gộp
(`PostMortemService.review_statuses`), không lưu vào `incidents.data`.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from src.api.audited import audited_route
from src.api.deps import current_user, require_role
from src.api.errors import ApiError, error_responses
from src.hitl.audit import get_audit_log
from src.hitl.commander import CommanderError, CommanderService
from src.hitl.proposals import ProposalService, get_proposal_service
from src.models.agent_trace import AgentTrace
from src.models.auth import User
from src.models.context import IncidentContext
from src.models.incident import (
    CommanderRequest,
    DiagnoseAccepted,
    Incident,
    IncidentDetail,
    IncidentListItem,
    IncidentStatus,
    Severity,
)
from src.services import agent_trace
from src.services.diagnosis_pipeline import DiagnosisPipeline, get_diagnosis_pipeline
from src.services.incident_context import IncidentContextService, get_incident_context_service
from src.services.incident_service import IncidentService, get_incident_service
from src.services.postmortem import PostMortemService, get_postmortem_service

# Route hành động → action audit cho lỗi chặn trước service (401 / 422). Route đọc không có trong map.
AUDITED_ACTIONS = {"set_commander": "incident.commander"}

router = APIRouter(prefix="/incidents", tags=["incidents"], route_class=audited_route(AUDITED_ACTIONS))
logger = logging.getLogger("itops.api.incidents")


@router.get("", response_model=list[IncidentListItem], responses=error_responses(401))
def list_incidents(
    status: IncidentStatus | None = None,
    service: str | None = None,
    severity: Severity | None = None,
    commander: Literal["me", "none"] | None = None,
    user: User = Depends(current_user),
    svc: IncidentService = Depends(get_incident_service),
    postmortems: PostMortemService = Depends(get_postmortem_service),
) -> list[IncidentListItem]:
    """Mới nhất trước. `service` khớp service có alert hoặc root cause. `commander=me`: incident mình là IC;
    `commander=none`: còn mở mà chưa có IC (G5-21, v2.41). Mỗi incident kèm `review_status` (G6-9)."""
    me = user.username if commander == "me" else None
    incs = svc.list_incidents(status, service, severity, commander=me, unassigned=commander == "none")
    reviews = postmortems.review_statuses(incs)
    return [IncidentListItem(**i.model_dump(), review_status=reviews.get(i.id)) for i in incs]


@router.get("/{incident_id}", response_model=IncidentDetail, responses=error_responses(401, 404))
def get_incident(
    incident_id: str,
    user: User = Depends(current_user),
    svc: IncidentService = Depends(get_incident_service),
    proposals: ProposalService = Depends(get_proposal_service),
    postmortems: PostMortemService = Depends(get_postmortem_service),
) -> IncidentDetail:
    inc = svc.get_incident(incident_id)
    if inc is None:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    inc.proposals = proposals.list_for_incident(incident_id)  # MVP-06, mới nhất trước
    if inc.proposals:  # trạng thái incident có thể vừa đổi do đề xuất hết hạn (tính lười)
        inc.status = svc.get_incident(incident_id).status
    inc.review_status = postmortems.review_statuses([inc]).get(incident_id)  # G6-9, sau khi trạng thái đã cập nhật
    try:
        get_audit_log().record_incident_view(user.username, incident_id, role=user.role)
    except Exception:
        # View là thao tác đọc: audit hỏng không được chặn người dùng xem / xử lý incident.
        logger.exception("Không ghi được incident.view cho actor=%s incident=%s", user.username, incident_id)
    return inc


@router.get("/{incident_id}/trace", response_model=AgentTrace, responses=error_responses(401, 404, 422))
def get_incident_trace(
    incident_id: str,
    generation: int | None = Query(default=None, ge=1, description="Lần chẩn đoán; bỏ trống = lần mới nhất"),
    user: User = Depends(current_user),
    svc: IncidentService = Depends(get_incident_service),
) -> AgentTrace:
    """Quá trình chẩn đoán (G5-30, PRD E.10): các bước của một lần chẩn đoán live (evidence layer, vòng ReAct, tool,
    lời gọi LLM, checklist, Verifier, tạo đề xuất), phẳng theo `seq`, cây qua `parent_seq`. Chỉ đọc, mọi vai trò đã
    đăng nhập. Incident chưa chẩn đoán / chẩn đoán trước G5-30 → `status = "empty"`. Có cả khi tắt Langfuse."""
    inc = svc.get_incident(incident_id)
    if inc is None:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    trace_url = inc.rca.trace_url if inc.rca is not None else None
    return agent_trace.get_trace(incident_id, generation, trace_url=trace_url)


@router.get("/{incident_id}/context", response_model=IncidentContext, responses=error_responses(401, 404))
async def get_incident_context(
    incident_id: str,
    user: User = Depends(current_user),
    svc: IncidentContextService = Depends(get_incident_context_service),
) -> IncidentContext:
    """Bối cảnh tức thời cho trang incident (G5-22): ảnh hưởng tới người dùng (golden signals của service đầu vào so với
    nền trước alert), thay đổi gần đây (pod / K8s Warning / rollout / đề xuất đã chạy; không có chaos), độ phủ dữ
    liệu. Dựng bằng code, chỉ đọc (`rca-reader`), cache 20 giây; nguồn lỗi → `partial`, phần còn lại vẫn trả."""
    ctx = await run_in_threadpool(svc.build, incident_id)
    if ctx is None:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    return ctx


@router.post(
    "/{incident_id}/diagnose",
    status_code=202,
    response_model=DiagnoseAccepted,
    responses=error_responses(401, 403, 404, 409),
)
def rediagnose(
    incident_id: str,
    user: User = Depends(require_role("sre")),
    pipeline: DiagnosisPipeline = Depends(get_diagnosis_pipeline),
) -> DiagnoseAccepted:
    """Chạy lại chẩn đoán (SRE). 409 nếu đang diagnosing / executing, đã resolved, hoặc có đề xuất `pending`.

    Trả ngay `diagnosing`; kết quả (`rca`, đề xuất `draft` của agent) xem lại qua GET /incidents/{id}.
    """
    res = pipeline.trigger(incident_id, f"{user.username} yêu cầu chẩn đoán lại")
    if res.outcome == "not_found":
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    if res.outcome == "pending_proposal":
        raise ApiError(409, "INVALID_STATE", "Đang có đề xuất chờ Team Lead duyệt, không chẩn đoán lại")
    if res.outcome == "error":
        raise ApiError(503, "UNAVAILABLE", "Không khởi động được chẩn đoán nền, thử lại sau")
    if res.outcome != "started":
        status = res.incident.status if res.incident else res.outcome
        raise ApiError(409, "INVALID_STATE", f"Không chẩn đoán lại được khi incident đang {status}")
    return DiagnoseAccepted(incident_id=incident_id, status="diagnosing")


def get_commander_service(incidents: IncidentService = Depends(get_incident_service)) -> CommanderService:
    """Dựng theo request để dùng đúng incident service / audit log hiện hành (test override được)."""
    return CommanderService(incidents)


@router.post(
    "/{incident_id}/commander",
    response_model=Incident,
    responses=error_responses(401, 403, 404, 409, 422),
)
async def set_commander(
    incident_id: str,
    body: CommanderRequest,
    user: User = Depends(current_user),
    svc: CommanderService = Depends(get_commander_service),
) -> Incident:
    """Nhận (`{"action": "claim"}`, SRE, khi chưa có IC) hoặc chuyển Incident Commander
    (`{"action": "transfer", "to": "sre2", "reason": "..."}`, IC hiện tại hoặc Team Lead). Trả incident sau thao tác."""
    try:
        if body.action == "claim":
            return await run_in_threadpool(svc.claim, incident_id, user.username, user.role)
        return await run_in_threadpool(svc.transfer, incident_id, user.username, user.role, body.to, body.reason)
    except CommanderError as e:
        err = ApiError(e.status, e.code, e.message)
        err.audited = True  # service đã ghi audit
        raise err from e
