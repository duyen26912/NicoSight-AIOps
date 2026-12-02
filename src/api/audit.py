"""Đọc audit log + kết quả kiểm tra hash chain (MVP-06). Chỉ đọc: không có endpoint sửa / xoá.

`?incident_id=`: chỉ bản ghi thuộc incident (`models.audit.concerns_incident`: target là incident hoặc proposal của
nó, hoặc `detail.incident_id`), gồm `incident.view` (ai đã xem).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from src.api.deps import current_user
from src.api.errors import error_responses
from src.hitl.audit import get_audit_log
from src.hitl.proposals import ProposalService, get_proposal_service
from src.models.audit import AuditLog, concerns_incident, verify_chain

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(current_user)])


@router.get("", response_model=AuditLog, responses=error_responses(401, 422))
def read_audit(
    limit: int = Query(default=200, ge=1, le=1000),
    incident_id: str | None = Query(default=None, description="Chỉ bản ghi thuộc incident này (G5-04)"),
    proposals: ProposalService = Depends(get_proposal_service),
) -> AuditLog:
    """Bản ghi mới nhất trước (tối đa `limit`); `chain_ok` / `broken_at` tính trên toàn bộ log."""
    log = get_audit_log()
    records = log.records()
    broken = verify_chain(records)
    if incident_id is not None:
        # Đọc store trực tiếp: xem audit không làm proposal hết hạn hay phát sinh audit mới.
        proposal_ids = {p.id for p in proposals.store.all() if p.incident_id == incident_id}
        records = [r for r in records if concerns_incident(r, incident_id, proposal_ids)]
    return AuditLog(items=list(reversed(records[-limit:])), chain_ok=broken is None, broken_at=broken)
