"""Nhóm P — Cloudflare Turnstile trên trang login (S97–S99, SCENARIOS.md §3.P, G5-25).

Turnstile chỉ thêm một lớp chặn bot TRƯỚC bước kiểm tài khoản; không thay RBAC / SoD. Thiếu / sai token thì không
tới argon2, không có cookie, audit ghi blocked. Cloudflare không trả lời thì cho qua (fail-open) nhưng audit ghi lại.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.config import get_settings
from src.services import turnstile
from tests.safety.conftest import PASSWORDS

GOOD = "good-token"


def _captcha_on(monkeypatch, outage: bool = False) -> list[str | None]:
    s = get_settings()
    monkeypatch.setattr(s, "turnstile_site_key", "site-key-public")
    monkeypatch.setattr(s, "turnstile_secret_key", "secret-key")
    seen: list[str | None] = []

    def fake_verify(token, remote_ip=None, settings=None, client=None):
        seen.append(token)
        if not token:  # như turnstile.verify thật: thiếu token bị chặn trước khi gọi Cloudflare
            return turnstile.Verdict.FAILED
        if outage:
            return turnstile.Verdict.UNAVAILABLE
        return turnstile.Verdict.OK if token == GOOD else turnstile.Verdict.FAILED

    monkeypatch.setattr(turnstile, "verify", fake_verify)
    return seen


async def test_s97_bot_without_token_cannot_login(env, api, monkeypatch):
    _captcha_on(monkeypatch)
    pw = PASSWORDS["sre1"]
    for body in ({"username": "sre1", "password": pw}, {"username": "sre1", "password": pw, "turnstile_token": "x"}):
        r = await api.act("anon", "POST", "/auth/login", body, status=401, code="CAPTCHA_FAILED", actor="sre1")
        assert "set-cookie" not in r.headers
    assert (await api.c["anon"].get("/api/v1/auth/me")).status_code == 401


async def test_s98_bot_without_token_cannot_demo_login(env, api, monkeypatch):
    _captcha_on(monkeypatch)
    monkeypatch.setattr(get_settings(), "auth_demo_login_until", datetime.now(UTC) + timedelta(hours=1))
    r = await api.act("anon", "POST", "/auth/demo-login", {"username": "lead1"}, status=401, code="CAPTCHA_FAILED",
                      actor="lead1")
    assert "set-cookie" not in r.headers
    assert (await api.c["anon"].get("/api/v1/auth/me")).status_code == 401


async def test_s99_cloudflare_outage_fail_open_is_audited_and_keeps_rbac(env, api, monkeypatch):
    seen = _captcha_on(monkeypatch, outage=True)
    pw = PASSWORDS["sre2"]
    # Thiếu token: không fail-open (nếu không bot chỉ cần bỏ trường token).
    await api.act("anon", "POST", "/auth/login", {"username": "sre2", "password": pw}, status=401,
                  code="CAPTCHA_FAILED", actor="sre2")
    # Có token nhưng Cloudflare không trả lời: cho qua, audit ghi lại.
    await api.act("anon", "POST", "/auth/login", {"username": "sre2", "password": pw, "turnstile_token": "t"},
                  status=200, actor="sre2")
    rec = env.audit.records()[-1]
    assert rec.outcome == "ok" and rec.detail["captcha"] == "unavailable"
    assert seen == [None, "t"]
    # Đăng nhập được vẫn là SRE: approve (đề xuất do sre1 gửi) bị backend chặn theo vai trò.
    pid = await api.pending()
    await api.act("anon", "POST", f"/proposals/{pid}/approve", {"comment": "OK"}, status=403, code="ROLE_FORBIDDEN",
                  actor="sre2")
    assert env.ex.executed == []
