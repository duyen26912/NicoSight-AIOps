"""Incident: danh sách, chi tiết, chạy lại chẩn đoán (contract MVP-02).

List + chi tiết đọc từ `IncidentService` trong bộ nhớ (đã chạy). `rca` do pipeline MVP-04
(`services/diagnosis_pipeline.py`) điền, `proposals` do HITL MVP-06; chưa chẩn đoán xong thì `null` / `[]`.
Tạo proposal (`POST /incidents/{id}/proposals`) nằm ở `api/proposals.py`.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from src.api.deps import current_user, require_role
from src.api.errors import ApiError, error_responses
from src.hitl.audit import get_audit_log
from src.hitl.proposals import ProposalService, get_proposal_service
from src.models.auth import User
from src.models.incident import DiagnoseAccepted, Incident, IncidentDetail, IncidentStatus, Severity
from src.services.diagnosis_pipeline import DiagnosisPipeline, get_diagnosis_pipeline
from src.services.incident_service import IncidentService, get_incident_service

router = APIRouter(prefix="/incidents", tags=["incidents"])
logger = logging.getLogger("itops.api.incidents")


@router.get("", response_model=list[Incident], responses=error_responses(401))
def list_incidents(
    status: IncidentStatus | None = None,
    service: str | None = None,
    severity: Severity | None = None,
    svc: IncidentService = Depends(get_incident_service),
) -> list[Incident]:
    """Mới nhất trước. `service` khớp service có alert hoặc root cause."""
    return svc.list_incidents(status, service, severity)


@router.get("/{incident_id}", response_model=IncidentDetail, responses=error_responses(401, 404))
def get_incident(
    incident_id: str,
    user: User = Depends(current_user),
    svc: IncidentService = Depends(get_incident_service),
    proposals: ProposalService = Depends(get_proposal_service),
) -> IncidentDetail:
    inc = svc.get_incident(incident_id)
    if inc is None:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    inc.proposals = proposals.list_for_incident(incident_id)  # MVP-06, mới nhất trước
    if inc.proposals:  # trạng thái incident có thể vừa đổi do đề xuất hết hạn (tính lười)
        inc.status = svc.get_incident(incident_id).status
    try:
        get_audit_log().record_incident_view(user.username, incident_id, role=user.role)
    except Exception:
        # View là thao tác đọc: audit hỏng không được chặn người dùng xem / xử lý incident.
        logger.exception("Không ghi được incident.view cho actor=%s incident=%s", user.username, incident_id)
    return inc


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
