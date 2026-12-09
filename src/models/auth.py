"""Tài khoản cố định và vai trò — contract MVP-02, hiện thực ở MVP-05.

3 tài khoản: `sre1`, `sre2` (role `sre`), `lead1` (role `lead`); mật khẩu hash argon2, đọc từ env.
Session là cookie httpOnly + SameSite; backend (không chỉ UI) chặn SRE approve.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["sre", "lead"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)
    # G5-25: token Cloudflare Turnstile (tối đa 2048 ký tự). Bắt buộc khi Turnstile bật, bỏ qua khi tắt.
    turnstile_token: str | None = Field(default=None, max_length=2048)


class User(BaseModel):
    """Trả về từ POST /auth/login và GET /auth/me."""

    username: str
    role: Role
    display_name: str = ""


class DemoLoginRequest(BaseModel):
    """POST /auth/demo-login (G5-23): chỉ username, không mật khẩu; chạy khi AUTH_DEMO_LOGIN_UNTIL còn hạn."""

    username: str = Field(..., min_length=1, max_length=64)
    turnstile_token: str | None = Field(default=None, max_length=2048)  # G5-25, như LoginRequest


class SwitchAccountRequest(BaseModel):
    """POST /auth/switch (G6-28): đang đăng nhập, chuyển sang tài khoản demo khác; chỉ khi demo-login đang bật."""

    username: str = Field(..., min_length=1, max_length=64)


class DemoLoginInfo(BaseModel):
    """GET /auth/demo-login: trang login đọc lúc chạy để biết có hiện nút đăng nhập nhanh không.

    Tắt thì `until` = null và `accounts` rỗng (không lộ danh sách tài khoản).
    """

    enabled: bool
    until: datetime | None = None
    accounts: list[User] = Field(default_factory=list)


class TurnstileInfo(BaseModel):
    """GET /auth/turnstile (G5-25): trang login đọc lúc chạy để biết có hiện widget Turnstile không.

    `site_key` là khoá công khai (nhúng vào trang); secret không bao giờ ra khỏi backend.
    """

    enabled: bool
    site_key: str | None = None
