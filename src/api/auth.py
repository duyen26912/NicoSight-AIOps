"""/auth/login, /auth/logout, /auth/me (contract MVP-02; hiện thực MVP-05).

Logic (argon2, ký cookie session) ở `services/auth.py`. Sai tài khoản / mật khẩu → 401
INVALID_CREDENTIALS (không nói rõ sai phần nào); chưa đăng nhập → 401 UNAUTHENTICATED.
`current_user` / `require_role(...)` ở `api/deps.py`.
"""

from __future__ import annotations

import logging
from urllib.parse import unquote, urlencode

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse

from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.hitl.audit import get_audit_log
from src.models.auth import LoginRequest, User
from src.services import auth

logger = logging.getLogger("itops.api.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=User, responses=error_responses(401, 422))
def login(body: LoginRequest, response: Response) -> User:
    """Đặt cookie session httpOnly và trả user + role. `def` (không async): argon2 verify chạy trong threadpool."""
    user = auth.authenticate(body.username, body.password)
    if user is None:
        logger.info("login thất bại: %s", body.username)
        get_audit_log().append(body.username, "auth.login", None, "blocked", {"code": "INVALID_CREDENTIALS"})
        raise ApiError(401, "INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu")
    auth.set_session_cookie(response, user)
    logger.info("login: %s (%s)", user.username, user.role)
    get_audit_log().append(user.username, "auth.login", None, "ok", role=user.role)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, session: str | None = Cookie(default=None, alias=auth.SESSION_COOKIE)) -> None:
    """Xoá cookie session. Không cần đăng nhập (gọi lại nhiều lần vẫn 204)."""
    if user := auth.verify_session(session):
        get_audit_log().append(user.username, "auth.logout", None, "ok", role=user.role)
    auth.clear_session_cookie(response)


@router.get("/me", response_model=User, responses=error_responses(401))
def me(user: User = Depends(current_user)) -> User:
    """Dashboard gọi khi tải trang để biết đang đăng nhập với vai trò nào.

    G4-25: nginx của các subdomain công cụ (Grafana / Prometheus / Jaeger / Alertmanager) dùng endpoint này làm
    `auth_request` (200 = cho qua, 401 = chuyển về /auth/continue).
    """
    return user


def _raw_rd(query: str) -> str | None:
    """`rd` = toàn bộ phần sau `rd=` (phải là tham số đầu tiên).

    nginx không URL-encode được (`return 302 .../continue?rd=https://$host$request_uri`), nên `&` trong query của
    công cụ (vd. `var-service=x&from=now-1h`) không được cắt thành tham số riêng. Bản đã encode (vòng qua /login)
    giải mã một lần.
    """
    if not query.startswith("rd="):
        return None
    rd = query[3:]
    return unquote(rd) if rd.lower().startswith("https%3a") else rd


@router.get("/continue", status_code=302, responses=error_responses(400))
def continue_to(
    request: Request,
    rd: str = Query(..., max_length=2048, description="URL https của công cụ; luôn là tham số cuối, không cần encode"),
    session: str | None = Cookie(default=None, alias=auth.SESSION_COOKIE),
) -> RedirectResponse:
    """G4-25: quay lại công cụ giám sát sau khi đăng nhập.

    nginx của subdomain công cụ gặp 401 → chuyển trình duyệt về đây với `rd` = URL đang mở. Đã đăng nhập → 302 về
    `rd`; chưa → 302 tới `/login?next=<chính URL này>` (form đăng nhập xong mở lại URL này). `rd` chỉ nhận https tới
    host trong SESSION_REDIRECT_HOSTS, ngược lại 400 (không thành open redirect).
    """
    target = auth.safe_redirect(_raw_rd(request.url.query))
    if target is None:
        raise ApiError(400, "INVALID_REDIRECT", "Đích chuyển hướng không được phép")
    if auth.verify_session(session) is not None:
        return RedirectResponse(target, status_code=302)
    back = "/api/v1/auth/continue?" + urlencode({"rd": target})
    return RedirectResponse("/login?" + urlencode({"next": back}), status_code=302)
