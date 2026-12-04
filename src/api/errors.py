"""Dạng lỗi chung của API (PRD §8.3): `{"error": {"code": "...", "message": "..."}}`.

- Route ném `ApiError(status, code, message)` khi cần mã nghiệp vụ (vd. SELF_APPROVAL_FORBIDDEN).
- `HTTPException` thường và lỗi validate của FastAPI cũng được đổi về dạng này.
- Webhook PagerDuty giữ dạng lỗi riêng của Events API v2 (trả JSONResponse trực tiếp).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

# Mã mặc định theo HTTP status khi route không chỉ định.
DEFAULT_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "INVALID_STATE",
    410: "EXPIRED",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    501: "NOT_IMPLEMENTED",
    503: "SERVICE_UNAVAILABLE",
}

# Mã nghiệp vụ đã chốt cho MVP — FE dựa vào đây để hiển thị thông báo.
#   401 UNAUTHENTICATED, INVALID_CREDENTIALS
#   403 ROLE_FORBIDDEN, SELF_APPROVAL_FORBIDDEN, ACTION_NOT_ALLOWED (ngoài allowlist/namespace)
#   409 INVALID_STATE (vd. approve proposal không ở pending), CHAOS_ALREADY_RUNNING, ALREADY_RETRACTED (G4-14)
#   422 VALIDATION_ERROR, KNOWLEDGE_LEAK (lý do thu hồi nhắc đề đánh giá, G4-14)
#   503 KNOWLEDGE_UNAVAILABLE (chạy không có DB nên không có kho tri thức, G4-14)
#   410 PROPOSAL_EXPIRED
#   429 CHAOS_COOLDOWN, RATE_LIMITED (chat quá CHAT_RATE_PER_MIN câu / phút, G5-11; hết CHAT_DAILY_BUDGET_USD trong ngày, G5-15)


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    """Schema để khai báo trong `responses=` của route (hiện trên /docs)."""

    error: ErrorBody


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(status_code=status_code, detail=message)
        self.code = code


def not_implemented(ticket: str) -> ApiError:
    """Stub của contract MVP-02: endpoint đã có schema, phần thân làm ở `ticket`."""
    return ApiError(501, "NOT_IMPLEMENTED", f"Chưa hiện thực, xem ticket {ticket}")


def error_json(status_code: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


async def _http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = getattr(exc, "code", None) or DEFAULT_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return error_json(exc.status_code, code, message, getattr(exc, "headers", None))


async def _validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = jsonable_encoder(exc.errors())
    parts = [f"{'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg', '')}" for e in errors]
    return error_json(422, "VALIDATION_ERROR", "; ".join(parts) or "Dữ liệu không hợp lệ")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)


# Dùng trong `responses=` của route để /docs liệt kê lỗi theo dạng chung.
def error_responses(*codes: int) -> dict[int | str, dict]:
    return {c: {"model": ErrorResponse} for c in codes}
