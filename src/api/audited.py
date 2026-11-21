"""Route class ghi audit cho request hành động bị chặn TRƯỚC khi tới service (MVP-06, G3-22).

Service (proposals, chaos) tự ghi audit cho mọi kết quả của nó. Còn lại hai đường chặn sớm mà service không
thấy: chưa đăng nhập (401 từ `current_user`) và body sai schema (422). `audited_route(...)` bắt hai loại lỗi
đó và ghi đúng 1 bản ghi `blocked`, nên mọi lần gọi hành động đều có đúng 1 bản ghi (INV-3,
tests/safety/SCENARIOS.md). Lỗi mà service đã ghi thì mang `audited = True` để không ghi lần nữa.

    router = APIRouter(route_class=audited_route({"inject": "chaos.inject"}))
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.errors import DEFAULT_CODES
from src.hitl.audit import get_audit_log
from src.services import auth

TargetFn = Callable[[Request], str | None]


def _path_target(request: Request) -> str | None:
    params = request.path_params
    return params.get("proposal_id") or params.get("incident_id")


def audited_route(actions: dict[str, str], target: TargetFn = _path_target) -> type[APIRoute]:
    """Route class: `actions` map tên hàm route → action trong audit. Route không có trong map (GET) không ghi."""

    class AuditedRoute(APIRoute):
        def get_route_handler(self) -> Callable:
            handler = super().get_route_handler()
            action = actions.get(self.name)
            if action is None:
                return handler

            async def audited(request: Request) -> Response:
                try:
                    return await handler(request)
                except (RequestValidationError, StarletteHTTPException) as exc:
                    if not getattr(exc, "audited", False):
                        audit_rejected(request, action, exc, target(request))
                    raise

            return audited

    return AuditedRoute


def audit_rejected(request: Request, action: str, exc: Exception, target: str | None) -> None:
    user = auth.verify_session(request.cookies.get(auth.SESSION_COOKIE))
    if isinstance(exc, RequestValidationError):
        status, code = 422, "VALIDATION_ERROR"
        message = "; ".join(f"{'.'.join(map(str, e.get('loc', ())))}: {e.get('msg', '')}" for e in exc.errors())
    else:
        status = exc.status_code
        code = getattr(exc, "code", None) or DEFAULT_CODES.get(status, f"HTTP_{status}")
        message = str(exc.detail)
    get_audit_log().append(
        user.username if user else "anonymous",
        action,
        target,
        "blocked",
        {"code": code, "status": status, "message": message[:300]},
        role=user.role if user else None,
    )
