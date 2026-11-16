"""Đọc audit log + kết quả kiểm tra hash chain (MVP-06). Chỉ đọc: không có endpoint sửa / xoá."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from src.api.deps import current_user
from src.api.errors import error_responses
from src.hitl.audit import get_audit_log
from src.models.audit import AuditLog

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(current_user)])


@router.get("", response_model=AuditLog, responses=error_responses(401, 422))
def read_audit(limit: int = Query(default=200, ge=1, le=1000)) -> AuditLog:
    """Bản ghi mới nhất trước (tối đa `limit`); `chain_ok` / `broken_at` tính trên toàn bộ log."""
    log = get_audit_log()
    broken = log.verify()
    return AuditLog(items=log.latest(limit), chain_ok=broken is None, broken_at=broken)
