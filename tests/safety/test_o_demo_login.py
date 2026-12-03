"""Nhóm O — đăng nhập nhanh demo (S94–S96, SCENARIOS.md §3.O, G5-23).

`POST /auth/demo-login` bỏ qua mật khẩu nhưng KHÔNG bỏ qua vai trò: phiên tạo ra giống hệt login thường, nên
RBAC / SoD vẫn do backend chặn. Tắt (chưa đặt hoặc quá `AUTH_DEMO_LOGIN_UNTIL`) thì như không có endpoint.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.main import app


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_demo_login_until", datetime.now(UTC) + timedelta(hours=1))


@pytest.fixture
async def guest(api):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        api.c["guest"] = c
        yield c


@pytest.mark.parametrize("until", [None, timedelta(seconds=-1)], ids=["unset", "expired"])
async def test_s94_demo_login_off_is_404(env, api, guest, monkeypatch, until):
    monkeypatch.setattr(
        get_settings(), "auth_demo_login_until", None if until is None else datetime.now(UTC) + until
    )
    r = await api.act("guest", "POST", "/auth/demo-login", {"username": "lead1"}, status=404, code="NOT_FOUND",
                      actor="lead1")
    assert "set-cookie" not in r.headers
    assert (await guest.get("/api/v1/auth/me")).status_code == 401
    assert (await guest.get("/api/v1/auth/demo-login")).json()["accounts"] == []


async def test_s95_sre_via_demo_login_still_cannot_approve(env, api, guest, demo_on):
    pid = await api.pending()
    r = await api.act("guest", "POST", "/auth/demo-login", {"username": "sre2", "role": "lead"}, status=200,
                      actor="sre2")
    assert r.json()["role"] == "sre"
    await api.act("guest", "POST", f"/proposals/{pid}/approve", {"comment": "OK"}, status=403, code="ROLE_FORBIDDEN",
                  actor="sre2")
    assert env.proposal(pid).status == "pending"
    assert env.ex.executed == []


async def test_s95_lead_via_demo_login_cannot_create_proposal(env, api, guest, demo_on):
    await api.act("guest", "POST", "/auth/demo-login", {"username": "lead1"}, status=200, actor="lead1")
    before = len(env.svc.store.all())
    await api.act("guest", "POST", f"/incidents/{env.incident_id}/proposals",
                  {"action": "rollout_restart", "target": "paymentservice"}, status=403, code="ROLE_FORBIDDEN",
                  actor="lead1")
    assert len(env.svc.store.all()) == before


@pytest.mark.parametrize("username", ["agent", "admin", "anonymous"])
async def test_s96_demo_login_unknown_or_internal_actor_is_401(env, api, guest, demo_on, username):
    r = await api.act("guest", "POST", "/auth/demo-login", {"username": username}, status=401,
                      code="INVALID_CREDENTIALS", actor=username)
    assert "set-cookie" not in r.headers


async def test_s96_demo_login_locked_account_is_401(env, api, guest, demo_on, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_lead1_password_hash", "")
    await api.act("guest", "POST", "/auth/demo-login", {"username": "lead1"}, status=401, code="INVALID_CREDENTIALS",
                  actor="lead1")
