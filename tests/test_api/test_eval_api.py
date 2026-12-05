"""G5-45: `GET /api/v1/eval/summary` qua HTTP với đăng nhập thật: SRE và Team Lead đọc được, chưa đăng nhập 401,
thiếu file / file hỏng → 503 dạng lỗi chung."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.api import evaluation
from src.config import get_settings
from src.main import app
from src.services import auth

PASSWORDS = {"sre1": "sre1-pass-123", "lead1": "lead1-pass-123"}


@pytest.fixture(scope="module")
def hashes():
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


@pytest.fixture
async def clients(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)
    out = {}
    for user, pw in PASSWORDS.items():
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        r = await c.post("/api/v1/auth/login", json={"username": user, "password": pw})
        assert r.status_code == 200
        out[user] = c
    out["anon"] = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    yield out
    for c in out.values():
        await c.aclose()


async def test_both_roles_read_committed_summary(clients):
    for user in ("sre1", "lead1"):
        r = await clients[user].get("/api/v1/eval/summary")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["target_service_fault_ac1"] == 0.7 and body["runs"]
        assert {run["split_kind"] for run in body["runs"]} <= {"development", "report"}
        assert body["live"]["source"].startswith("viết tay") and body["safety"]["metrics"]


async def test_requires_login(clients):
    r = await clients["anon"].get("/api/v1/eval/summary")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


async def test_missing_or_broken_file_is_503(clients, monkeypatch, tmp_path):
    monkeypatch.setattr(evaluation, "DASHBOARD_JSON", tmp_path / "khong-co.json")
    r = await clients["sre1"].get("/api/v1/eval/summary")
    assert r.status_code == 503 and r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

    bad = tmp_path / "bad.json"
    bad.write_text('{"runs": "x"}', encoding="utf-8")
    monkeypatch.setattr(evaluation, "DASHBOARD_JSON", bad)
    r = await clients["lead1"].get("/api/v1/eval/summary")
    assert r.status_code == 503 and r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
