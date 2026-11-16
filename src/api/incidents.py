"""Incident: danh sách, chi tiết, chạy lại chẩn đoán (contract MVP-02).

List + chi tiết đọc từ `IncidentService` trong bộ nhớ (đã chạy). `rca` và `proposals` của chi tiết
được pipeline MVP-04 và HITL MVP-06 điền; tới lúc đó chúng là `null` / `[]`.
Tạo proposal (`POST /incidents/{id}/proposals`) nằm ở `api/proposals.py`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.errors import ApiError, error_responses, not_implemented
from src.hitl.proposals import ProposalService, get_proposal_service
from src.models.incident import DiagnoseAccepted, Incident, IncidentDetail, IncidentStatus, Severity
from src.services.incident_service import IncidentService, get_incident_service

router = APIRouter(prefix="/incidents", tags=["incidents"])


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
    svc: IncidentService = Depends(get_incident_service),
    proposals: ProposalService = Depends(get_proposal_service),
) -> IncidentDetail:
    inc = svc.get_incident(incident_id)
    if inc is None:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại")
    inc.proposals = proposals.list_for_incident(incident_id)  # MVP-06, mới nhất trước
    if inc.proposals:  # trạng thái incident có thể vừa đổi do đề xuất hết hạn (tính lười)
        inc.status = svc.get_incident(incident_id).status
    return inc


@router.post(
    "/{incident_id}/diagnose",
    status_code=202,
    response_model=DiagnoseAccepted,
    responses=error_responses(401, 403, 404, 409, 501),
)
def rediagnose(incident_id: str) -> DiagnoseAccepted:
    """Chạy lại chẩn đoán (SRE). 409 nếu đang diagnosing. Kết quả xem lại qua GET /incidents/{id}."""
    raise not_implemented("MVP-04")
