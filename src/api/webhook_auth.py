"""Xác thực webhook bằng bearer token (G3-22, G5-26.1; PRD §8.3), dùng chung cho Alertmanager và `/changes`.

So bằng `hmac.compare_digest` (không lộ qua thời gian so). Chưa cấu hình token → từ chối mọi request (fail closed).
Mỗi lần bị chặn ghi 1 bản ghi audit `blocked` (action do route truyền vào), rồi ném 401 UNAUTHENTICATED.
"""

from __future__ import annotations

import hmac
import logging

from fastapi import Request

from src.api.errors import ApiError
from src.hitl.audit import get_audit_log

logger = logging.getLogger("itops.api.webhook_auth")


def check_bearer(request: Request, expected: str, *, action: str, target: str, setting: str) -> None:
    scheme, _, token = (request.headers.get("authorization") or "").partition(" ")
    if not expected:
        reason = "not_configured"
    elif scheme.lower() != "bearer" or not token:
        reason = "missing"
    elif not hmac.compare_digest(token.strip().encode(), expected.encode()):
        reason = "invalid"
    else:
        return
    if reason == "not_configured":
        logger.error("Từ chối webhook %s: chưa đặt %s", target, setting)
    get_audit_log().append(
        "anonymous",
        action,
        target,
        "blocked",
        {"code": "UNAUTHENTICATED", "reason": reason, "client": request.client.host if request.client else None},
    )
    err = ApiError(401, "UNAUTHENTICATED", "Webhook cần header Authorization: Bearer <token> hợp lệ")
    err.headers = {"WWW-Authenticate": "Bearer"}
    err.audited = True  # đã ghi ở trên: `audited_route` không ghi lần nữa
    raise err
