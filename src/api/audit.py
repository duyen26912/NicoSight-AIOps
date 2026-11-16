"""Đọc audit log + kết quả kiểm tra hash chain (contract MVP-02; hiện thực MVP-06)."""

from __future__ import annotations

from fastapi import APIRouter

from src.api.errors import error_responses, not_implemented
from src.models.audit import AuditLog

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=AuditLog, responses=error_responses(401, 501))
def read_audit(limit: int = 200) -> AuditLog:
    """Bản ghi mới nhất trước (tối đa `limit`); `chain_ok` tính trên toàn bộ log."""
    raise not_implemented("MVP-06")
