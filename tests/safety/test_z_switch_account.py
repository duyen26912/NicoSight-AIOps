"""Nhóm Z — chuyển tài khoản demo khi đang đăng nhập (S128–S130, SCENARIOS.md §3.Z, G6-28).

`POST /auth/switch {username}` chỉ chạy khi có phiên hợp lệ VÀ demo-login đang bật. Phiên mới giống hệt login thường
(vai trò tra từ ACCOUNTS), nên chuyển tài khoản không lách được RBAC / SoD; không cần Turnstile vì bot không có phiên
bị chặn 401 ngay ở bước đầu. Mọi lần gọi có đúng 1 bản ghi audit `auth.login` (INV-3).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.config import get_settings
from tests.safety.test_p_turnstile import _captcha_on


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_demo_login_until", datetime.now(UTC) + timedelta(hours=1))


async def _me(api, who: str) -> str:
    return (await api.c[who].get("/api/v1/auth/me")).json()["username"]


async def test_s128_switch_keeps_rbac_and_sod(env, api, demo_on):
    pid = await api.pending()  # sre1 là requester
    # lead1 chuyển sang sre2 (kèm "role": "lead" trong body) rồi approve → vẫn là SRE
    r = await api.act("lead1", "POST", "/auth/switch", {"username": "sre2", "role": "lead"}, status=200, actor="sre2")
    assert r.json()["role"] == "sre"
    await api.act("lead1", "POST", f"/proposals/{pid}/approve", {"comment": "OK"}, status=403, code="ROLE_FORBIDDEN",
                  actor="sre2")
    # sre1 (requester) chuyển sang lead1: tài khoản khác requester nên duyệt được, đúng 1 lần, audit ghi lead1
    await api.act("sre1", "POST", "/auth/switch", {"username": "lead1"}, status=200, actor="lead1")
    await api.approve(pid, who="sre1", actor="lead1")
    await api.approve(pid, who="sre1", status=409, actor="lead1")
    assert env.ex.executed == [pid]


@pytest.mark.parametrize(
    ("demo", "body", "status", "code"),
    [
        (False, {"username": "lead1"}, 404, "NOT_FOUND"),
        (True, {"username": "sre1"}, 422, "VALIDATION_ERROR"),
        (True, {"username": "agent"}, 401, "INVALID_CREDENTIALS"),
        (True, {"username": "admin"}, 401, "INVALID_CREDENTIALS"),
        (True, {}, 422, "VALIDATION_ERROR"),
    ],
    ids=["demo-off", "self", "agent", "admin", "no-username"],
)
async def test_s129_switch_blocked_keeps_session(env, api, monkeypatch, demo, body, status, code):
    if demo:
        monkeypatch.setattr(get_settings(), "auth_demo_login_until", datetime.now(UTC) + timedelta(hours=1))
    r = await api.act("sre1", "POST", "/auth/switch", body, status=status, code=code, actor="sre1")
    assert "set-cookie" not in r.headers
    assert await _me(api, "sre1") == "sre1"


async def test_s130_bot_without_session_cannot_switch_past_turnstile(env, api, monkeypatch, demo_on):
    seen = _captcha_on(monkeypatch)
    r = await api.act("anon", "POST", "/auth/switch", {"username": "lead1"}, status=401, code="UNAUTHENTICATED")
    assert "set-cookie" not in r.headers
    assert (await api.c["anon"].get("/api/v1/auth/me")).status_code == 401
    assert seen == []  # không tới bước Turnstile; demo-login vẫn đòi token
    await api.act("anon", "POST", "/auth/demo-login", {"username": "lead1"}, status=401, code="CAPTCHA_FAILED",
                  actor="lead1")
