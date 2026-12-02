"""Đăng nhập 3 tài khoản cố định + cookie session ký HMAC (MVP-05).

- Tài khoản: `sre1`, `sre2` (role `sre`), `lead1` (role `lead`). Danh sách và vai trò cố định trong code;
  chỉ mật khẩu (hash argon2) đọc từ env `AUTH_<USERNAME>_PASSWORD_HASH`. Hash rỗng = tài khoản bị khoá.
- Session không lưu phía server: cookie `itops_session` = `<username>.<exp>.<chữ ký>`, chữ ký là
  HMAC-SHA256 bằng `SESSION_SECRET`. Vai trò luôn tra lại từ `ACCOUNTS`, không tin giá trị trong cookie.
  Restart backend không làm mất phiên (nếu `SESSION_SECRET` cố định). Đánh đổi: logout chỉ xoá cookie
  trên trình duyệt, token đã lộ vẫn hợp lệ tới hết hạn (`SESSION_TTL_MINUTES`, mặc định 8 giờ).
- G5-23: đăng nhập nhanh không mật khẩu cho buổi demo, chỉ khi `AUTH_DEMO_LOGIN_UNTIL` còn hạn. Phiên tạo ra giống
  hệt login thường nên RBAC / SoD không đổi; tài khoản bị khoá (chưa có hash) vẫn không vào được.
- Cookie httpOnly + SameSite=Lax (chặn gửi kèm POST từ site khác) + Secure khi `SESSION_COOKIE_SECURE`.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Response

from src.config import Settings, get_settings
from src.models.auth import Role, User

logger = logging.getLogger("itops.auth")

SESSION_COOKIE = "itops_session"


@dataclass(frozen=True)
class Account:
    username: str
    role: Role
    display_name: str


ACCOUNTS: dict[str, Account] = {
    a.username: a
    for a in (
        Account("sre1", "sre", "SRE 1"),
        Account("sre2", "sre", "SRE 2"),
        Account("lead1", "lead", "Team Lead"),
    )
}

_hasher = PasswordHasher()
_process_secret = secrets.token_bytes(32)  # dùng khi SESSION_SECRET rỗng (dev)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """Hash giả để user không tồn tại / bị khoá cũng tốn thời gian verify như user thật (chống dò user)."""
    return _hasher.hash(secrets.token_urlsafe(16))


def _password_hash(username: str, settings: Settings) -> str:
    return getattr(settings, f"auth_{username}_password_hash", "").strip()


def _to_user(account: Account) -> User:
    return User(username=account.username, role=account.role, display_name=account.display_name)


def authenticate(username: str, password: str, settings: Settings | None = None) -> User | None:
    """User nếu đúng tài khoản + mật khẩu; None nếu sai, không tồn tại hoặc tài khoản bị khoá."""
    settings = settings or get_settings()
    account = ACCOUNTS.get(username)
    stored = _password_hash(username, settings) if account else ""
    try:
        _hasher.verify(stored or _dummy_hash(), password)
    except VerificationError:  # sai mật khẩu (VerifyMismatchError là lớp con)
        return None
    except InvalidHashError:
        logger.error("AUTH_%s_PASSWORD_HASH không phải hash argon2 hợp lệ, tài khoản bị khoá", username.upper())
        return None
    if account is None or not stored:
        return None
    return _to_user(account)


def demo_login_until(settings: Settings | None = None, now: datetime | None = None) -> datetime | None:
    """Mốc hết hạn nếu đăng nhập nhanh (G5-23) đang bật; None nếu tắt (chưa đặt hoặc đã qua)."""
    settings = settings or get_settings()
    until = settings.auth_demo_login_until
    if until is None or until <= (now or datetime.now(UTC)):
        return None
    return until


def demo_accounts(settings: Settings | None = None) -> list[User]:
    """Tài khoản đăng nhập nhanh được: theo thứ tự ACCOUNTS, bỏ tài khoản bị khoá."""
    settings = settings or get_settings()
    return [_to_user(a) for u, a in ACCOUNTS.items() if _password_hash(u, settings)]


def demo_login(username: str, settings: Settings | None = None, now: datetime | None = None) -> User | None:
    """User nếu đăng nhập nhanh đang bật và tài khoản tồn tại, chưa bị khoá; ngược lại None.

    Người gọi kiểm `demo_login_until` trước để phân biệt "tắt" (404) với "sai tài khoản" (401).
    """
    settings = settings or get_settings()
    account = ACCOUNTS.get(username)
    if demo_login_until(settings, now) is None or account is None or not _password_hash(username, settings):
        return None
    return _to_user(account)


def warn_locked_accounts(settings: Settings | None = None) -> list[str]:
    """Log tài khoản chưa có hash (không đăng nhập được). Gọi lúc khởi động."""
    settings = settings or get_settings()
    locked = [u for u in ACCOUNTS if not _password_hash(u, settings)]
    if locked:
        logger.warning(
            "Tài khoản chưa đặt mật khẩu, không đăng nhập được: %s (đặt AUTH_<USER>_PASSWORD_HASH, "
            "sinh bằng `python scripts/hash_password.py`)",
            ", ".join(locked),
        )
    if until := demo_login_until(settings):
        logger.warning(
            "Đăng nhập nhanh demo ĐANG BẬT tới %s (POST /auth/demo-login không cần mật khẩu, G5-23)", until.isoformat()
        )
    if bool(settings.turnstile_site_key.strip()) != bool(settings.turnstile_secret_key.strip()):
        logger.warning("Turnstile TẮT: chỉ đặt một trong TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY (cần cả hai, G5-25)")
    if not settings.session_secret:
        logger.warning("SESSION_SECRET rỗng: dùng khoá ngẫu nhiên, restart backend là mất mọi phiên đăng nhập")
    return locked


# ---------------- session ----------------
def _secret(settings: Settings) -> bytes:
    return settings.session_secret.encode() if settings.session_secret else _process_secret


def _sign(payload: str, settings: Settings) -> str:
    return hmac.new(_secret(settings), payload.encode(), hashlib.sha256).hexdigest()


def create_session(user: User, settings: Settings | None = None, now: float | None = None) -> str:
    settings = settings or get_settings()
    exp = int((time.time() if now is None else now) + settings.session_ttl_minutes * 60)
    payload = f"{user.username}.{exp}"
    return f"{payload}.{_sign(payload, settings)}"


def verify_session(token: str | None, settings: Settings | None = None, now: float | None = None) -> User | None:
    """User của token; None nếu thiếu, sai chữ ký, hết hạn hoặc tài khoản đã bị khoá."""
    if not token:
        return None
    settings = settings or get_settings()
    username, _, rest = token.partition(".")
    exp_str, _, sig = rest.partition(".")
    if not (username and exp_str.isdigit() and sig):
        return None
    if not hmac.compare_digest(sig, _sign(f"{username}.{exp_str}", settings)):
        return None
    if int(exp_str) <= (time.time() if now is None else now):
        return None
    account = ACCOUNTS.get(username)
    if account is None or not _password_hash(username, settings):  # bị khoá sau khi đăng nhập → mất phiên
        return None
    return _to_user(account)


def _cookie_domain(settings: Settings) -> str | None:
    return settings.session_cookie_domain.strip().lstrip(".") or None


def _delete_cookie(response: Response, settings: Settings, domain: str | None) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", domain=domain, httponly=True, secure=settings.session_cookie_secure, samesite="lax"
    )


def set_session_cookie(response: Response, user: User, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    domain = _cookie_domain(settings)
    if domain:
        # G4-25: cookie host-only cũ (trước khi bật domain) cùng tên sẽ bị gửi kèm → xoá để chỉ còn một cookie.
        _delete_cookie(response, settings, None)
    response.set_cookie(
        SESSION_COOKIE,
        create_session(user, settings),
        max_age=settings.session_ttl_minutes * 60,
        path="/",
        domain=domain,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    domain = _cookie_domain(settings)
    _delete_cookie(response, settings, None)
    if domain:
        _delete_cookie(response, settings, domain)


def redirect_hosts(settings: Settings | None = None) -> frozenset[str]:
    settings = settings or get_settings()
    return frozenset(h.strip().lower() for h in settings.session_redirect_hosts.split(",") if h.strip())


def safe_redirect(rd: str | None, settings: Settings | None = None, exact_host: str | None = None) -> str | None:
    """`rd` nếu là URL https tới host trong SESSION_REDIRECT_HOSTS (không user:pass, không cổng lạ); ngược lại None.

    `exact_host`: phần host như người gọi đã tách (vd. đoạn path đầu tiên), phải trùng hostname parse được.
    """
    if not rd or len(rd) > 2048 or any(c in rd for c in "\\\r\n\t"):
        return None
    try:
        u = urlsplit(rd)
        port = u.port
    except ValueError:
        return None
    if u.scheme != "https" or u.username or u.password or port not in (None, 443) or not u.hostname:
        return None
    if exact_host is not None and exact_host.lower() != u.hostname.lower():
        return None
    return rd if u.hostname.lower() in redirect_hosts(settings) else None
