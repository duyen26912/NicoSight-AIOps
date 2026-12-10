"""MVP-05: đăng nhập 3 tài khoản cố định, cookie session httpOnly, require_role chặn ở backend."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import require_role
from src.config import get_settings
from src.main import app
from src.services import auth

PASSWORDS = {"sre1": "sre1-pass-123", "sre2": "sre2-pass-123", "lead1": "lead1-pass-123"}


@pytest.fixture(scope="module")
def hashes() -> dict[str, str]:
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


@pytest.fixture(autouse=True)
def accounts(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)
    monkeypatch.setattr(s, "session_cookie_secure", False)
    app.dependency_overrides.clear()


@pytest.fixture
async def api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def login(api: AsyncClient, username: str, password: str | None = None):
    return await api.post(
        "/api/v1/auth/login", json={"username": username, "password": password or PASSWORDS[username]}
    )


# ---------------- login / me / logout ----------------
@pytest.mark.parametrize(("username", "role"), [("sre1", "sre"), ("sre2", "sre"), ("lead1", "lead")])
async def test_login_sets_httponly_cookie_and_me_returns_user(api, username, role):
    r = await login(api, username)
    assert r.status_code == 200
    assert r.json()["username"] == username and r.json()["role"] == role

    set_cookie = r.headers["set-cookie"].lower()
    assert set_cookie.startswith(f"{auth.SESSION_COOKIE}=")
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie and "path=/" in set_cookie
    assert "secure" not in set_cookie

    me = await api.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json() == r.json()


async def test_wrong_password_is_401_without_cookie(api):
    r = await login(api, "sre1", "sai-mat-khau")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "set-cookie" not in r.headers


async def test_unknown_user_gets_same_401(api):
    r = await login(api, "admin", "whatever-123")
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_locked_account_cannot_login(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_sre2_password_hash", "")
    r = await login(api, "sre2")
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_malformed_hash_config_is_401_not_500(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_sre1_password_hash", "khong-phai-hash")
    r = await login(api, "sre1")
    assert r.status_code == 401


async def test_empty_body_is_422(api):
    r = await api.post("/api/v1/auth/login", json={"username": "", "password": ""})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_me_without_cookie_is_401(api):
    r = await api.get("/api/v1/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("path", ["incidents", "alerts"])
async def test_operational_lists_require_valid_session(api, path):
    expired = auth.create_session(auth._to_user(auth.ACCOUNTS["sre1"]), now=0)
    for token in (None, "invalid", expired):
        if token is not None:
            api.cookies.set(auth.SESSION_COOKIE, token)
        r = await api.get(f"/api/v1/{path}")
        assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("username", ["sre1", "lead1"])
async def test_operational_lists_available_after_login(api, username):
    assert (await login(api, username)).status_code == 200
    for path in ("incidents", "alerts"):
        r = await api.get(f"/api/v1/{path}")
        assert r.status_code == 200 and isinstance(r.json(), list)


async def test_logout_clears_cookie(api):
    await login(api, "sre1")
    r = await api.post("/api/v1/auth/logout")
    assert r.status_code == 204
    assert f'{auth.SESSION_COOKIE}=""' in r.headers["set-cookie"] or "max-age=0" in r.headers["set-cookie"].lower()
    assert (await api.get("/api/v1/auth/me")).status_code == 401
    assert (await api.post("/api/v1/auth/logout")).status_code == 204  # gọi lại vẫn được


async def test_secure_flag_when_enabled(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "session_cookie_secure", True)
    r = await login(api, "lead1")
    assert "secure" in r.headers["set-cookie"].lower()


# ---------------- token session ----------------
def _user(username: str):
    return auth.verify_session(auth.create_session(auth._to_user(auth.ACCOUNTS[username])))


def test_session_round_trip():
    assert _user("lead1").role == "lead"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: "lead1" + t[len("sre1") :],  # đổi username, giữ chữ ký → sai chữ ký
        lambda t: t[:-1] + ("0" if t[-1] != "0" else "1"),  # sửa chữ ký
        lambda t: t.rsplit(".", 1)[0],  # bỏ chữ ký
        lambda t: "",
        lambda t: "a.b.c",
    ],
)
def test_tampered_token_is_rejected(mutate):
    token = auth.create_session(auth._to_user(auth.ACCOUNTS["sre1"]))
    assert auth.verify_session(mutate(token)) is None


def test_expired_token_is_rejected():
    token = auth.create_session(auth._to_user(auth.ACCOUNTS["sre1"]), now=time.time() - 10 * 3600)
    assert auth.verify_session(token) is None


def test_token_signed_with_other_secret_is_rejected(monkeypatch):
    token = auth.create_session(auth._to_user(auth.ACCOUNTS["sre1"]))
    monkeypatch.setattr(get_settings(), "session_secret", "khoa-khac-" + "y" * 32)
    assert auth.verify_session(token) is None


def test_session_dies_when_account_locked(monkeypatch):
    token = auth.create_session(auth._to_user(auth.ACCOUNTS["sre1"]))
    monkeypatch.setattr(get_settings(), "auth_sre1_password_hash", "")
    assert auth.verify_session(token) is None


async def test_forged_cookie_is_401(api):
    api.cookies.set(auth.SESSION_COOKIE, "lead1.9999999999.deadbeef")
    r = await api.get("/api/v1/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


# ---------------- require_role ----------------
async def test_sre_calling_lead_endpoint_is_403(api):
    """Reset môi trường chỉ Team Lead (MVP-09). Approve / reject: xem tests/test_api/test_proposals_api.py."""
    await login(api, "sre1")
    r = await api.post("/api/v1/chaos/reset")
    assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"


async def test_require_role_dependency(api):
    from fastapi import Depends, FastAPI

    from src.api.errors import install_error_handlers

    mini = FastAPI()
    install_error_handlers(mini)

    @mini.get("/lead-only")
    def lead_only(user=Depends(require_role("lead"))):
        return {"user": user.username}

    async with AsyncClient(transport=ASGITransport(app=mini), base_url="http://test") as c:
        for username, expected in (("sre1", 403), ("lead1", 200)):
            token = auth.create_session(auth._to_user(auth.ACCOUNTS[username]))
            c.cookies.set(auth.SESSION_COOKIE, token)
            r = await c.get("/lead-only")
            assert r.status_code == expected, username
        c.cookies.clear()
        assert (await c.get("/lead-only")).status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/v1/proposals/p_x/approve"),
        ("get", "/api/v1/proposals/p_x"),
        ("get", "/api/v1/audit"),
        ("get", "/api/v1/chaos"),
    ],
)
async def test_protected_endpoints_need_login(api, method, path):
    r = await api.request(method.upper(), path)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_require_role_needs_a_role():
    with pytest.raises(ValueError):
        require_role()


def test_warn_locked_accounts(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_sre2_password_hash", "")
    assert auth.warn_locked_accounts(s) == ["sre2"]


# ---------------- G4-25: cookie domain cha + /auth/continue cho subdomain công cụ ----------------
TOOL = "https://c5-grafana-t060.example.dev/d/aiops-service-detail?var-service=frontend"


@pytest.fixture
def tools(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "session_cookie_domain", "example.dev")
    monkeypatch.setattr(s, "session_redirect_hosts", "c5-grafana-t060.example.dev, C5-PROM-T060.example.dev")


@pytest.fixture
async def dash():
    """Client ở host dashboard thuộc domain cha (cookie Domain=example.dev mới được gửi lại)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://c5-app-t060.example.dev") as ac:
        yield ac


async def test_no_domain_by_default(api):
    r = await login(api, "sre1")
    assert "domain=" not in r.headers["set-cookie"].lower()


async def test_cookie_domain_set_and_old_host_cookie_removed(api, tools):
    r = await login(api, "sre1")
    cookies = [c.lower() for c in r.headers.get_list("set-cookie")]
    new = [c for c in cookies if "domain=example.dev" in c]
    old = [c for c in cookies if "domain=" not in c]
    assert len(new) == 1 and "max-age=0" not in new[0] and "httponly" in new[0]
    assert len(old) == 1 and "max-age=0" in old[0]  # cookie host-only cũ bị xoá


async def test_logout_clears_both_cookies(api, tools):
    await login(api, "sre1")
    r = await api.post("/api/v1/auth/logout")
    cookies = [c.lower() for c in r.headers.get_list("set-cookie")]
    assert len(cookies) == 2 and all("max-age=0" in c for c in cookies)
    assert any("domain=example.dev" in c for c in cookies)


C = "/api/v1/auth/continue/"


async def test_continue_redirects_to_tool_when_logged_in(dash, tools):
    await login(dash, "lead1")
    r = await dash.get(C + TOOL.removeprefix("https://"))
    assert r.status_code == 302 and r.headers["location"] == TOOL


async def test_continue_sends_to_login_when_logged_out(dash, tools):
    r = await dash.get(C + TOOL.removeprefix("https://"))
    assert r.status_code == 302
    from urllib.parse import parse_qs, urlsplit

    nxt = parse_qs(urlsplit(r.headers["location"]).query)["next"][0]
    assert r.headers["location"].startswith("/login?next=")
    assert nxt == C + TOOL.removeprefix("https://")  # form login mở lại URL này (đường dẫn tương đối, safeNext)


async def test_continue_rejects_forged_cookie(dash, tools):
    dash.cookies.set(auth.SESSION_COOKIE, "lead1.9999999999.forged", domain="example.dev")
    r = await dash.get(C + "c5-grafana-t060.example.dev/")
    assert r.status_code == 302 and r.headers["location"].startswith("/login?")


@pytest.mark.parametrize(
    "path",
    [
        "evil.example.com/",
        "c5-grafana-t060.example.dev.evil.com/",
        "user:pw@c5-grafana-t060.example.dev/",
        "evil.com@c5-grafana-t060.example.dev/",
        "c5-grafana-t060.example.dev:8443/",
        "c5-grafana-t060.example.dev%2F@evil.com/",
        "/evil.com/",
        "example.dev/",  # domain cha không nằm trong danh sách
        "",
    ],
)
async def test_continue_rejects_unsafe_redirect(dash, tools, path):
    await login(dash, "lead1")
    r = await dash.get(C + path)
    assert r.status_code in (400, 404)
    if r.status_code == 400:
        assert r.json()["error"]["code"] == "INVALID_REDIRECT"
    assert "location" not in r.headers


async def test_continue_disabled_without_hosts(api):
    await login(api, "lead1")
    r = await api.get(C + "c5-grafana-t060.example.dev/")
    assert r.status_code == 400


async def test_continue_host_match_is_case_insensitive(dash, tools):
    await login(dash, "lead1")
    r = await dash.get(C + "c5-prom-t060.example.dev/graph")
    assert r.status_code == 302 and r.headers["location"] == "https://c5-prom-t060.example.dev/graph"


@pytest.mark.parametrize(
    "tail",
    [
        "d/x?var-service=frontend&from=now-1h",
        "query?g0.expr=sum%28a%29+%2B+sum%28b%29&g0.tab=0",  # PromQL có "+" và "%2B": giữ nguyên byte
        "query?g0.expr=rate%28x%5B5m%5D%29%26y",
        "trace/abc123",
        "",
    ],
)
async def test_continue_keeps_tool_url_bytes(dash, tools, tail):
    """URL công cụ nằm trong path, query gốc là query của request: không decode lần nào."""
    await login(dash, "sre1")
    r = await dash.get(C + "c5-grafana-t060.example.dev/" + tail)
    assert r.status_code == 302 and r.headers["location"] == "https://c5-grafana-t060.example.dev/" + tail


async def test_continue_host_without_trailing_slash(dash, tools):
    """Rewrite của Next bỏ "/" cuối: /continue/<host> vẫn về trang chủ công cụ."""
    await login(dash, "sre1")
    r = await dash.get(C + "c5-grafana-t060.example.dev")
    assert r.status_code == 302 and r.headers["location"] == "https://c5-grafana-t060.example.dev"


async def test_continue_round_trip_through_login(dash, tools):
    tail = "query?g0.expr=sum%28a%29+%2B+sum%28b%29&g0.tab=0"
    r = await dash.get(C + "c5-prom-t060.example.dev/" + tail)
    from urllib.parse import parse_qs, urlsplit

    nxt = parse_qs(urlsplit(r.headers["location"]).query)["next"][0]
    await login(dash, "sre1")
    r2 = await dash.get(nxt)
    assert r2.status_code == 302 and r2.headers["location"] == "https://c5-prom-t060.example.dev/" + tail


# ---------------- G5-23: đăng nhập nhanh demo ----------------
DEMO = "/api/v1/auth/demo-login"


@pytest.fixture
def audit_log():
    from src.hitl.audit import AuditLog, set_audit_log

    log = AuditLog()
    set_audit_log(log)
    yield log
    set_audit_log(None)


def _demo_until(monkeypatch, delta: timedelta | None):
    until = None if delta is None else datetime.now(UTC) + delta
    monkeypatch.setattr(get_settings(), "auth_demo_login_until", until)


@pytest.mark.parametrize("delta", [None, timedelta(seconds=-1)], ids=["unset", "expired"])
async def test_demo_login_off_is_404_and_hides_accounts(api, monkeypatch, audit_log, delta):
    _demo_until(monkeypatch, delta)
    info = await api.get(DEMO)
    assert info.status_code == 200
    assert info.json() == {"enabled": False, "until": None, "accounts": []}

    r = await api.post(DEMO, json={"username": "lead1"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert "set-cookie" not in r.headers
    assert (await api.get("/api/v1/auth/me")).status_code == 401
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.action, rec.outcome) == ("lead1", "auth.login", "blocked")
    assert rec.detail["method"] == "demo" and rec.detail["code"] == "NOT_FOUND"


async def test_demo_login_info_lists_unlocked_accounts(api, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    monkeypatch.setattr(get_settings(), "auth_sre2_password_hash", "")
    body = (await api.get(DEMO)).json()
    assert body["enabled"] is True and body["until"]
    assert [a["username"] for a in body["accounts"]] == ["sre1", "lead1"]
    assert body["accounts"][1] == {"username": "lead1", "role": "lead", "display_name": "Team Lead"}


@pytest.mark.parametrize(("username", "role"), [("sre1", "sre"), ("sre2", "sre"), ("lead1", "lead")])
async def test_demo_login_sets_same_session_as_password_login(api, monkeypatch, audit_log, username, role):
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(DEMO, json={"username": username})
    assert r.status_code == 200 and r.json()["username"] == username and r.json()["role"] == role
    set_cookie = r.headers["set-cookie"].lower()
    assert set_cookie.startswith(f"{auth.SESSION_COOKIE}=") and "httponly" in set_cookie and "samesite=lax" in set_cookie

    me = await api.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json() == r.json()
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.action, rec.outcome) == (username, "auth.login", "ok")
    assert rec.detail == {"method": "demo", "role": role}


@pytest.mark.parametrize("username", ["admin", "LEAD1", "lead1 ", "agent"])
async def test_demo_login_unknown_user_is_401(api, monkeypatch, audit_log, username):
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(DEMO, json={"username": username})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "set-cookie" not in r.headers
    rec = audit_log.records()[-1]
    assert rec.outcome == "blocked" and rec.detail == {"method": "demo", "code": "INVALID_CREDENTIALS"}


async def test_demo_login_locked_account_is_401(api, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    monkeypatch.setattr(get_settings(), "auth_lead1_password_hash", "")
    r = await api.post(DEMO, json={"username": "lead1"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_demo_login_ignores_role_in_body(api, monkeypatch):
    """Vai trò luôn tra từ ACCOUNTS: gửi kèm role lead không nâng quyền sre1."""
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(DEMO, json={"username": "sre1", "role": "lead"})
    assert r.status_code == 200 and r.json()["role"] == "sre"
    assert (await api.get("/api/v1/auth/me")).json()["role"] == "sre"


async def test_demo_login_empty_body_is_422(api, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(DEMO, json={"username": ""})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_demo_login_until_boundary():
    now = datetime(2026, 12, 18, 11, 0, tzinfo=UTC)
    s = get_settings().model_copy(update={"auth_demo_login_until": now})
    assert auth.demo_login_until(s, now=now) is None  # đúng mốc = đã tắt
    assert auth.demo_login_until(s, now=now - timedelta(seconds=1)) == now
    assert auth.demo_login("sre1", s, now=now) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        ("  ", None),
        ("2026-12-18T18:00:00+07:00", datetime(2026, 12, 18, 11, 0, tzinfo=UTC)),
        ("2026-12-18T11:00:00Z", datetime(2026, 12, 18, 11, 0, tzinfo=UTC)),
    ],
)
def test_demo_login_until_env_parsing(monkeypatch, raw, expected):
    from src.config import Settings

    monkeypatch.setenv("AUTH_DEMO_LOGIN_UNTIL", raw)
    assert Settings(_env_file=None).auth_demo_login_until == expected


def test_demo_login_until_requires_timezone(monkeypatch):
    from pydantic import ValidationError

    from src.config import Settings

    monkeypatch.setenv("AUTH_DEMO_LOGIN_UNTIL", "2026-12-18T18:00:00")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_warn_when_demo_login_on(monkeypatch, caplog):
    _demo_until(monkeypatch, timedelta(hours=2))
    with caplog.at_level("WARNING", logger="itops.auth"):
        auth.warn_locked_accounts()
    assert any("demo" in m and "ĐANG BẬT" in m for m in caplog.messages)


# ---------------- G5-25: Cloudflare Turnstile ----------------
LOGIN = "/api/v1/auth/login"
GOOD_TOKEN = "good-token"


@pytest.fixture
def captcha(monkeypatch):
    """Bật Turnstile; siteverify giả: GOOD_TOKEN → OK, "down" → UNAVAILABLE, còn lại → FAILED. Ghi lại các lần gọi."""
    from src.services import turnstile

    s = get_settings()
    monkeypatch.setattr(s, "turnstile_site_key", "site-key-public")
    monkeypatch.setattr(s, "turnstile_secret_key", "secret-key")
    calls: list[tuple[str | None, str | None]] = []

    def fake_verify(token, remote_ip=None, settings=None, client=None):
        calls.append((token, remote_ip))
        if token == GOOD_TOKEN:
            return turnstile.Verdict.OK
        if token == "down":
            return turnstile.Verdict.UNAVAILABLE
        return turnstile.Verdict.FAILED

    monkeypatch.setattr(turnstile, "verify", fake_verify)
    return calls


async def test_turnstile_info_off_by_default(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "turnstile_site_key", "site-key-public")  # thiếu secret = tắt
    assert (await api.get("/api/v1/auth/turnstile")).json() == {"enabled": False, "site_key": None}


async def test_turnstile_info_on_exposes_only_site_key(api, captcha):
    body = (await api.get("/api/v1/auth/turnstile")).json()
    assert body == {"enabled": True, "site_key": "site-key-public"}
    assert "secret-key" not in str(body)


async def test_turnstile_off_login_unchanged(api, audit_log):
    r = await api.post(LOGIN, json={"username": "sre1", "password": PASSWORDS["sre1"]})
    assert r.status_code == 200
    assert audit_log.records()[-1].detail == {"role": "sre"}


@pytest.mark.parametrize("token", [None, "", "bad-token"], ids=["missing", "empty", "bad"])
async def test_turnstile_bad_token_blocks_before_password(api, captcha, audit_log, monkeypatch, token):
    checked: list[str] = []
    monkeypatch.setattr(auth, "authenticate", lambda u, p: checked.append(u))
    body = {"username": "sre1", "password": PASSWORDS["sre1"]}
    if token is not None:
        body["turnstile_token"] = token
    r = await api.post(LOGIN, json=body)
    assert r.status_code == 401 and r.json()["error"]["code"] == "CAPTCHA_FAILED"
    assert "set-cookie" not in r.headers and checked == []
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.action, rec.outcome) == ("sre1", "auth.login", "blocked")
    assert rec.detail == {"code": "CAPTCHA_FAILED"}


async def test_turnstile_good_token_logs_in_and_forwards_client_ip(api, captcha, audit_log):
    r = await api.post(
        LOGIN,
        json={"username": "lead1", "password": PASSWORDS["lead1"], "turnstile_token": GOOD_TOKEN},
        headers={"CF-Connecting-IP": "203.0.113.7"},
    )
    assert r.status_code == 200 and r.json()["role"] == "lead"
    assert captcha == [(GOOD_TOKEN, "203.0.113.7")]
    assert audit_log.records()[-1].detail == {"captcha": "ok", "role": "lead"}


async def test_turnstile_good_token_wrong_password_still_401(api, captcha, audit_log):
    r = await api.post(LOGIN, json={"username": "sre1", "password": "sai", "turnstile_token": GOOD_TOKEN})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert audit_log.records()[-1].detail == {"captcha": "ok", "code": "INVALID_CREDENTIALS"}


async def test_turnstile_cloudflare_down_is_fail_open(api, captcha, audit_log):
    r = await api.post(LOGIN, json={"username": "sre1", "password": PASSWORDS["sre1"], "turnstile_token": "down"})
    assert r.status_code == 200
    assert audit_log.records()[-1].detail == {"captcha": "unavailable", "role": "sre"}


async def test_turnstile_token_too_long_is_422(api, captcha):
    r = await api.post(LOGIN, json={"username": "sre1", "password": "x", "turnstile_token": "t" * 2049})
    assert r.status_code == 422 and captcha == []


async def test_turnstile_demo_login(api, captcha, audit_log, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(DEMO, json={"username": "lead1"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "CAPTCHA_FAILED"
    assert audit_log.records()[-1].detail == {"method": "demo", "code": "CAPTCHA_FAILED"}

    r = await api.post(DEMO, json={"username": "lead1", "turnstile_token": GOOD_TOKEN})
    assert r.status_code == 200 and r.json()["role"] == "lead"
    assert audit_log.records()[-1].detail == {"method": "demo", "captcha": "ok", "role": "lead"}


async def test_turnstile_demo_login_off_is_404_without_calling_cloudflare(api, captcha, monkeypatch):
    _demo_until(monkeypatch, None)
    r = await api.post(DEMO, json={"username": "lead1", "turnstile_token": GOOD_TOKEN})
    assert r.status_code == 404 and captcha == []


@pytest.mark.parametrize("username", ["sre1", "lead1"])
async def test_changelog_requires_session_and_returns_release_notes(api, username):
    response = await api.get("/api/v1/changelog")
    assert response.status_code == 401

    assert (await login(api, username)).status_code == 200
    response = await api.get("/api/v1/changelog")
    assert response.status_code == 200
    entries = response.json()
    first_release = next(entry for entry in entries if entry["version"] == "v0.1.0")
    assert first_release["date"] == "2026-11-19"
    assert "### Thêm" in first_release["markdown"]


# ---------------- G6-28: chuyển tài khoản demo khi đang đăng nhập ----------------
SWITCH = "/api/v1/auth/switch"


@pytest.mark.parametrize(("start", "to", "role"), [("sre1", "lead1", "lead"), ("lead1", "sre2", "sre"), ("sre2", "sre1", "sre")])
async def test_switch_sets_new_session_without_turnstile(api, monkeypatch, audit_log, start, to, role):
    _demo_until(monkeypatch, timedelta(hours=2))
    assert (await login(api, start)).status_code == 200
    monkeypatch.setattr(get_settings(), "turnstile_site_key", "site")
    monkeypatch.setattr(get_settings(), "turnstile_secret_key", "secret")
    # Turnstile bật: demo-login không token bị chặn (không gọi Cloudflare), switch có phiên thì không cần token.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as guest:
        blocked = await guest.post(DEMO, json={"username": to})
    assert blocked.status_code == 401 and blocked.json()["error"]["code"] == "CAPTCHA_FAILED"

    r = await api.post(SWITCH, json={"username": to})
    assert r.status_code == 200 and r.json()["username"] == to and r.json()["role"] == role
    set_cookie = r.headers["set-cookie"].lower()
    assert set_cookie.startswith(f"{auth.SESSION_COOKIE}=") and "httponly" in set_cookie
    assert (await api.get("/api/v1/auth/me")).json() == r.json()
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.action, rec.outcome) == (to, "auth.login", "ok")
    assert rec.detail == {"method": "switch", "from": start, "role": role}


async def test_switch_without_session_is_401_and_audited(api, monkeypatch, audit_log):
    _demo_until(monkeypatch, timedelta(hours=2))
    r = await api.post(SWITCH, json={"username": "lead1"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert "set-cookie" not in r.headers
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.action, rec.outcome) == ("anonymous", "auth.login", "blocked")


@pytest.mark.parametrize("delta", [None, timedelta(seconds=-1)], ids=["unset", "expired"])
async def test_switch_when_demo_off_is_404(api, monkeypatch, audit_log, delta):
    assert (await login(api, "sre1")).status_code == 200
    _demo_until(monkeypatch, delta)
    r = await api.post(SWITCH, json={"username": "lead1"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert "set-cookie" not in r.headers
    assert (await api.get("/api/v1/auth/me")).json()["username"] == "sre1"
    rec = audit_log.records()[-1]
    assert (rec.actor, rec.outcome) == ("sre1", "blocked")
    assert rec.detail == {"method": "switch", "to": "lead1", "code": "NOT_FOUND", "role": "sre"}


@pytest.mark.parametrize(
    ("to", "status", "code"),
    [("sre1", 422, "VALIDATION_ERROR"), ("admin", 401, "INVALID_CREDENTIALS"), ("agent", 401, "INVALID_CREDENTIALS"),
     ("LEAD1", 401, "INVALID_CREDENTIALS"), ("", 422, "VALIDATION_ERROR")],
)
async def test_switch_rejects_self_unknown_and_empty(api, monkeypatch, audit_log, to, status, code):
    _demo_until(monkeypatch, timedelta(hours=2))
    assert (await login(api, "sre1")).status_code == 200
    before = len(audit_log.records())
    r = await api.post(SWITCH, json={"username": to})
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert "set-cookie" not in r.headers
    assert (await api.get("/api/v1/auth/me")).json()["username"] == "sre1"
    new = audit_log.records()[before:]
    assert len(new) == 1 and (new[0].actor, new[0].action, new[0].outcome) == ("sre1", "auth.login", "blocked")
    assert new[0].detail["code"] == code


async def test_switch_to_locked_account_is_401(api, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    assert (await login(api, "sre1")).status_code == 200
    monkeypatch.setattr(get_settings(), "auth_lead1_password_hash", "")
    r = await api.post(SWITCH, json={"username": "lead1"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_switch_ignores_role_in_body(api, monkeypatch):
    _demo_until(monkeypatch, timedelta(hours=2))
    assert (await login(api, "lead1")).status_code == 200
    r = await api.post(SWITCH, json={"username": "sre2", "role": "lead"})
    assert r.status_code == 200 and r.json()["role"] == "sre"
    assert (await api.get("/api/v1/auth/me")).json()["role"] == "sre"
