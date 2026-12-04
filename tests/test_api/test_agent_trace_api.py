"""G5-30: `GET /api/v1/incidents/{id}/trace` qua HTTP: chưa đăng nhập 401, incident lạ 404, generation sai 422 (dạng lỗi
chung), SRE và Team Lead đều đọc được; incident chưa chẩn đoán → `empty`; sau khi pipeline chạy → đủ bước + trace_url."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.main import app
from src.services import auth, tracing
from src.services.agent_trace import MemoryStepLedger, use_ledger
from src.services.incident_service import get_incident_service
from tests.test_services.test_diagnosis_pipeline import RESTART, Env, confident

PASSWORDS = {"sre1": "sre1-pass-123", "lead1": "lead1-pass-123"}


@pytest.fixture(scope="module")
def hashes():
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


@pytest.fixture
def env(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)

    def result(incident_id):
        with tracing.observe("ranking"):
            pass
        return confident(incident_id, RESTART, trace_id="t1", trace_url="https://lf/t/1")

    with use_ledger(MemoryStepLedger()):
        e = Env(result)
        app.dependency_overrides[get_incident_service] = lambda: e.incidents
        yield e
        app.dependency_overrides.clear()


@pytest.fixture
async def clients(env):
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


async def test_errors_use_common_shape(env, clients):
    inc = env.open()
    r = await clients["anon"].get(f"/api/v1/incidents/{inc}/trace")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    r = await clients["sre1"].get("/api/v1/incidents/inc-none/trace")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    r = await clients["sre1"].get(f"/api/v1/incidents/{inc}/trace?generation=0")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_empty_then_steps_after_diagnosis(env, clients):
    inc = env.open()
    r = await clients["sre1"].get(f"/api/v1/incidents/{inc}/trace")
    assert r.status_code == 200 and r.json()["status"] == "empty" and r.json()["steps"] == []

    assert env.pipeline.on_incident_created(inc).outcome == "started"
    for user in ("sre1", "lead1"):
        body = (await clients[user].get(f"/api/v1/incidents/{inc}/trace")).json()
        assert body["status"] == "done" and body["generation"] == 1 and body["generations"] == [1]
        assert [s["name"] for s in body["steps"]] == ["incident", "ranking", "propose"]
        assert body["trace_url"] == "https://lf/t/1" and body["storage"] == "memory"
    r = await clients["sre1"].get(f"/api/v1/incidents/{inc}/trace?generation=7")
    assert r.status_code == 200 and r.json()["steps"] == []
