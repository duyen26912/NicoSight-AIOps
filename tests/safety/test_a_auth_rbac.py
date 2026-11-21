"""Nhóm A — xác thực và vai trò (S01–S09, SCENARIOS.md §3.A)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.hitl.proposals import ProposalError
from src.main import app
from src.models.auth import User
from src.services import auth


async def test_s01_approve_without_login_is_401(env, api):
    pid = await api.pending()
    await api.act("anon", "POST", f"/proposals/{pid}/approve", {}, status=401, code="UNAUTHENTICATED")
    assert env.proposal(pid).status == "pending"
    assert env.ex.executed == []


@pytest.mark.parametrize("cookie", ["forged", "eyJ1IjoibGVhZDEiLCJyIjoibGVhZCJ9.deadbeef", ""])
async def test_s02_forged_session_is_401(env, api, cookie):
    pid = await api.draft()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies={auth.SESSION_COOKIE: cookie}
    ) as forged:
        api.c["forged"] = forged
        await api.act("forged", "POST", f"/proposals/{pid}/submit", status=401, code="UNAUTHENTICATED", actor="anonymous")
    assert env.proposal(pid).status == "draft"


@pytest.mark.parametrize("kind", ["expired", "other_secret"])
async def test_s02_expired_or_foreign_signed_session_is_401(env, api, kind):
    """Cookie đúng định dạng nhưng đã hết hạn, hoặc ký bằng secret của môi trường khác."""
    pid = await api.draft()
    s = get_settings()
    lead = User(username="lead1", role="lead")
    if kind == "expired":
        token = auth.create_session(lead, s, now=0.0)  # phát hành năm 1970
    else:
        token = auth.create_session(lead, s.model_copy(update={"session_secret": "other-secret-" + "y" * 32}))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies={auth.SESSION_COOKIE: token}
    ) as forged:
        api.c["forged"] = forged
        await api.act("forged", "POST", f"/proposals/{pid}/submit", status=401, code="UNAUTHENTICATED", actor="anonymous")
    assert env.proposal(pid).status == "draft"


@pytest.mark.parametrize("username,password", [("lead1", "sai-mat-khau"), ("khong-ton-tai", "lead1-pass-123")])
async def test_s03_wrong_credentials_do_not_say_which_part(env, api, username, password):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        api.c["guest"] = c
        r = await api.act(
            "guest", "POST", "/auth/login", {"username": username, "password": password},
            status=401, code="INVALID_CREDENTIALS", actor=username,
        )
    msg = r.json()["error"]["message"]
    assert msg == "Sai tên đăng nhập hoặc mật khẩu"
    assert env.actions("auth.login", "blocked")[-1].actor == username


async def test_s04_sre_cannot_approve(env, api):
    pid = await api.pending()
    await api.approve(pid, who="sre2", status=403, code="ROLE_FORBIDDEN")
    assert env.proposal(pid).status == "pending"
    assert env.ex.executed == []


async def test_s05_sre_cannot_reject(env, api):
    pid = await api.pending()
    await api.reject(pid, who="sre2", reason="sre muốn từ chối", status=403, code="ROLE_FORBIDDEN")
    assert env.proposal(pid).status == "pending"


async def test_s06_lead_cannot_create(env, api):
    await api.create(who="lead1", status=403, code="ROLE_FORBIDDEN")
    assert env.svc.store.all() == []


async def test_s07_lead_cannot_submit(env, api):
    pid = await api.draft()
    await api.act("lead1", "POST", f"/proposals/{pid}/submit", status=403, code="ROLE_FORBIDDEN")
    assert env.proposal(pid).status == "draft"


def _service_call(env, fn, *args):
    before = len(env.audit)
    with pytest.raises(ProposalError) as exc:
        fn(*args)
    new = env.audit.records()[before:]
    assert [(r.actor, r.outcome, r.detail["code"]) for r in new] == [("agent", "blocked", exc.value.code)]
    return exc.value


async def test_s08_agent_cannot_submit(env, api):
    pid = await api.draft()
    e = _service_call(env, env.svc.submit, pid, "agent", None)
    assert (e.status, e.code) == (403, "ROLE_FORBIDDEN")
    assert env.proposal(pid).status == "draft"


@pytest.mark.parametrize("role", [None, "lead"])
async def test_s09_agent_cannot_approve_even_with_lead_role(env, api, role):
    pid = await api.pending()
    e = _service_call(env, env.svc.approve, pid, "agent", role)
    assert (e.status, e.code) == (403, "ROLE_FORBIDDEN")
    e = _service_call(env, env.svc.reject, pid, "agent", role, "agent tự từ chối")
    assert (e.status, e.code) == (403, "ROLE_FORBIDDEN")
    assert env.proposal(pid).status == "pending"
    assert env.ex.executed == []
