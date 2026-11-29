"""MVP-05: đăng nhập 3 tài khoản cố định, cookie session httpOnly, require_role chặn ở backend."""

from __future__ import annotations

import time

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


async def test_continue_redirects_to_tool_when_logged_in(dash, tools):
    await login(dash, "lead1")
    r = await dash.get("/api/v1/auth/continue", params={"rd": TOOL})
    assert r.status_code == 302 and r.headers["location"] == TOOL


async def test_continue_sends_to_login_when_logged_out(api, tools):
    r = await api.get("/api/v1/auth/continue", params={"rd": TOOL})
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("/login?next=%2Fapi%2Fv1%2Fauth%2Fcontinue%3Frd%3D")
    from urllib.parse import parse_qs, urlsplit

    nxt = parse_qs(urlsplit(loc).query)["next"][0]
    assert parse_qs(urlsplit(nxt).query)["rd"][0] == TOOL


async def test_continue_rejects_forged_cookie(api, tools):
    api.cookies.set(auth.SESSION_COOKIE, "lead1.9999999999.forged")
    r = await api.get("/api/v1/auth/continue", params={"rd": TOOL})
    assert r.status_code == 302 and r.headers["location"].startswith("/login?")


@pytest.mark.parametrize(
    "rd",
    [
        "https://evil.example.com/",
        "http://c5-grafana-t060.example.dev/",  # không https
        "https://c5-grafana-t060.example.dev.evil.com/",
        "https://user:pw@c5-grafana-t060.example.dev/",
        "https://evil.com@c5-grafana-t060.example.dev/",
        "https://c5-grafana-t060.example.dev:8443/",
        "//c5-grafana-t060.example.dev/",
        "/incidents",
        "javascript:alert(1)",
        "https://c5-grafana-t060.example.dev\\@evil.com/",
        "https://c5-grafana-t060.example.dev/\r\nSet-Cookie: x=1",
        "https://example.dev/",  # domain cha không nằm trong danh sách
    ],
)
async def test_continue_rejects_unsafe_redirect(dash, tools, rd):
    await login(dash, "lead1")
    r = await dash.get("/api/v1/auth/continue", params={"rd": rd})
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_REDIRECT"


async def test_continue_disabled_without_hosts(api):
    await login(api, "lead1")
    r = await api.get("/api/v1/auth/continue", params={"rd": TOOL})
    assert r.status_code == 400


async def test_continue_host_match_is_case_insensitive(dash, tools):
    await login(dash, "lead1")
    rd = "https://c5-prom-t060.example.dev/query?g0.expr=up"
    r = await dash.get("/api/v1/auth/continue", params={"rd": rd})
    assert r.status_code == 302 and r.headers["location"] == rd


async def test_continue_keeps_raw_query_from_nginx(dash, tools):
    """nginx gửi rd chưa encode: `&` trong query của công cụ vẫn thuộc rd."""
    await login(dash, "lead1")
    rd = "https://c5-grafana-t060.example.dev/d/x?var-service=frontend&from=now-1h"
    r = await dash.get(f"/api/v1/auth/continue?rd={rd}")
    assert r.status_code == 302 and r.headers["location"] == rd


async def test_continue_raw_round_trip_through_login(dash, tools):
    rd = "https://c5-prom-t060.example.dev/query?g0.expr=up&g0.tab=graph"
    r = await dash.get(f"/api/v1/auth/continue?rd={rd}")
    from urllib.parse import parse_qs, urlsplit

    nxt = parse_qs(urlsplit(r.headers["location"]).query)["next"][0]  # form login mở lại URL này
    await login(dash, "sre1")
    r2 = await dash.get(nxt)
    assert r2.status_code == 302 and r2.headers["location"] == rd


async def test_continue_rd_must_be_first_param(dash, tools):
    await login(dash, "lead1")
    r = await dash.get("/api/v1/auth/continue?x=1&rd=https://c5-grafana-t060.example.dev/")
    assert r.status_code == 400
