"""Đọc audit log + kết quả kiểm tra hash chain (MVP-06). Chỉ đọc: không có endpoint sửa / xoá.

`?incident_id=`: chỉ bản ghi thuộc incident (`models.audit.concerns_incident`: target là incident hoặc proposal của
nó, hoặc `detail.incident_id`), gồm `incident.view` (ai đã xem). Contract ở G5-03, hiện thực ở G5-04 (đang 501).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from src.api.deps import current_user
from src.api.errors import error_responses, not_implemented
from src.hitl.audit import get_audit_log
from src.models.audit import AuditLog

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(current_user)])


@router.get("", response_model=AuditLog, responses=error_responses(401, 422, 501))
def read_audit(
    limit: int = Query(default=200, ge=1, le=1000),
    incident_id: str | None = Query(default=None, description="Chỉ bản ghi thuộc incident này (G5-04)"),
) -> AuditLog:
    """Bản ghi mới nhất trước (tối đa `limit`); `chain_ok` / `broken_at` tính trên toàn bộ log."""
    if incident_id is not None:
        raise not_implemented("G5-04")
    log = get_audit_log()
    broken = log.verify()
    return AuditLog(items=log.latest(limit), chain_ok=broken is None, broken_at=broken)
