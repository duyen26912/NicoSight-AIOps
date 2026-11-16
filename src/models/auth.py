"""Tài khoản cố định và vai trò — contract MVP-02, hiện thực ở MVP-05.

3 tài khoản: `sre1`, `sre2` (role `sre`), `lead1` (role `lead`); mật khẩu hash argon2, đọc từ env.
Session là cookie httpOnly + SameSite; backend (không chỉ UI) chặn SRE approve.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["sre", "lead"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class User(BaseModel):
    """Trả về từ POST /auth/login và GET /auth/me."""

    username: str
    role: Role
    display_name: str = ""
