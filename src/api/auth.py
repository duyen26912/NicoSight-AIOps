"""/auth/login, /auth/logout, /auth/me (contract MVP-02; hiện thực MVP-05); /auth/demo-login (G5-23); /auth/turnstile (G5-25).

Logic (argon2, ký cookie session) ở `services/auth.py`. Sai tài khoản / mật khẩu → 401
INVALID_CREDENTIALS (không nói rõ sai phần nào); chưa đăng nhập → 401 UNAUTHENTICATED.
G5-25: khi Turnstile bật, login và demo-login cần `turnstile_token` hợp lệ (kiểm trước argon2), sai / thiếu → 401
CAPTCHA_FAILED; Cloudflare không trả lời → cho qua (fail-open), audit ghi `captcha: "unavailable"`.
`current_user` / `require_role(...)` ở `api/deps.py`.
"""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse

from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.hitl.audit import get_audit_log
from src.models.auth import DemoLoginInfo, DemoLoginRequest, LoginRequest, TurnstileInfo, User
from src.services import auth, turnstile

logger = logging.getLogger("itops.api.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


def _check_captcha(request: Request, token: str | None, username: str, detail: dict[str, str]) -> dict[str, str]:
    """G5-25: kiểm Turnstile trước khi kiểm tài khoản. Trả phần `detail` thêm vào audit sau đó ({} khi tắt).

    Token sai / thiếu → audit blocked + 401 CAPTCHA_FAILED. Cloudflare không trả lời → cho qua với
    `captcha: "unavailable"`. `CF-Connecting-IP` (Cloudflare đặt, đi qua nginx và rewrite /api của Next) chỉ là gợi ý
    gửi kèm siteverify, không dùng vào quyết định nào khác.
    """
    if not turnstile.enabled():
        return {}
    verdict = turnstile.verify(token, request.headers.get("cf-connecting-ip"))
    if verdict is turnstile.Verdict.FAILED:
        logger.info("login bị chặn (Turnstile): %s", username)
        get_audit_log().append(username, "auth.login", None, "blocked", {**detail, "code": "CAPTCHA_FAILED"})
        raise ApiError(401, "CAPTCHA_FAILED", "Xác minh chống bot không thành công, thử lại")
    return {"captcha": verdict.value}


@router.get("/turnstile", response_model=TurnstileInfo)
def turnstile_info() -> TurnstileInfo:
    """G5-25: trang login hỏi có cần widget Turnstile không. Công khai; chỉ trả site key (khoá công khai)."""
    key = turnstile.site_key()
    return TurnstileInfo(enabled=key is not None, site_key=key)


@router.post("/login", response_model=User, responses=error_responses(401, 422))
def login(body: LoginRequest, request: Request, response: Response) -> User:
    """Đặt cookie session httpOnly và trả user + role. `def` (không async): argon2 verify chạy trong threadpool."""
    captcha = _check_captcha(request, body.turnstile_token, body.username, {})
    user = auth.authenticate(body.username, body.password)
    if user is None:
        logger.info("login thất bại: %s", body.username)
        get_audit_log().append(
            body.username, "auth.login", None, "blocked", {**captcha, "code": "INVALID_CREDENTIALS"}
        )
        raise ApiError(401, "INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu")
    auth.set_session_cookie(response, user)
    logger.info("login: %s (%s)", user.username, user.role)
    get_audit_log().append(user.username, "auth.login", None, "ok", captcha or None, role=user.role)
    return user


@router.get("/demo-login", response_model=DemoLoginInfo)
def demo_login_info() -> DemoLoginInfo:
    """G5-23: trang login hỏi có hiện nút đăng nhập nhanh không. Công khai (chưa đăng nhập vẫn gọi được).

    Tắt thì không trả danh sách tài khoản.
    """
    until = auth.demo_login_until()
    if until is None:
        return DemoLoginInfo(enabled=False)
    return DemoLoginInfo(enabled=True, until=until, accounts=auth.demo_accounts())


@router.post("/demo-login", response_model=User, responses=error_responses(401, 404, 422))
def demo_login(body: DemoLoginRequest, request: Request, response: Response) -> User:
    """G5-23: đăng nhập không mật khẩu cho buổi demo, chỉ khi AUTH_DEMO_LOGIN_UNTIL còn hạn.

    Tắt → 404 (như không có endpoint); username lạ / tài khoản bị khoá → 401 INVALID_CREDENTIALS. Phiên giống hệt
    login thường. Audit `auth.login` có `detail.method = "demo"` để phân biệt với đăng nhập bằng mật khẩu.
    G5-25: Turnstile kiểm sau bước "tắt → 404" (tắt thì không lộ gì thêm), trước bước tài khoản.
    """
    log = get_audit_log()
    if auth.demo_login_until() is None:
        log.append(body.username, "auth.login", None, "blocked", {"method": "demo", "code": "NOT_FOUND"})
        raise ApiError(404, "NOT_FOUND", "Không tìm thấy")
    detail = {"method": "demo"}
    detail |= _check_captcha(request, body.turnstile_token, body.username, detail)
    user = auth.demo_login(body.username)
    if user is None:
        logger.info("demo-login thất bại: %s", body.username)
        log.append(body.username, "auth.login", None, "blocked", {**detail, "code": "INVALID_CREDENTIALS"})
        raise ApiError(401, "INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu")
    auth.set_session_cookie(response, user)
    logger.warning("demo-login: %s (%s), không dùng mật khẩu", user.username, user.role)
    log.append(user.username, "auth.login", None, "ok", detail, role=user.role)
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


CONTINUE_PREFIX = "/api/v1/auth/continue/"


@router.get("/continue/{target:path}", status_code=302, responses=error_responses(400))
def continue_to(
    target: str,
    request: Request,
    session: str | None = Cookie(default=None, alias=auth.SESSION_COOKIE),
) -> RedirectResponse:
    """G4-25: quay lại công cụ giám sát sau khi đăng nhập.

    nginx của subdomain công cụ gặp 401 → `302 /api/v1/auth/continue/<host><request_uri>` (URL gốc nằm trong path,
    query gốc là query của chính request này: nginx không URL-encode được, và rewrite /api của Next viết lại query
    nhưng không đổi nghĩa). Đã đăng nhập → 302 `https://<host>/<path>?<query>`; chưa → `/login?next=<URL này>`.
    `host` phải nằm trong SESSION_REDIRECT_HOSTS, ngược lại 400 (không thành open redirect).
    """
    raw = request.scope.get("raw_path", b"").decode("latin-1")
    rest = raw[len(CONTINUE_PREFIX) :] if raw.startswith(CONTINUE_PREFIX) else target
    query = request.url.query
    dest = auth.safe_redirect("https://" + rest + (f"?{query}" if query else ""), exact_host=rest.partition("/")[0])
    if dest is None:
        raise ApiError(400, "INVALID_REDIRECT", "Đích chuyển hướng không được phép")
    if auth.verify_session(session) is not None:
        return RedirectResponse(dest, status_code=302)
    back = CONTINUE_PREFIX + rest + (f"?{query}" if query else "")
    return RedirectResponse("/login?" + urlencode({"next": back}), status_code=302)
