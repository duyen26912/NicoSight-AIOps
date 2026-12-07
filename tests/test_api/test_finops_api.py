"""G5-02: `GET /api/v1/finops/summary` qua HTTP với đăng nhập thật: cả SRE và Team Lead đọc được, chưa đăng nhập 401,
`days` ngoài 1–31 → 422 dạng lỗi chung; số lấy từ sổ `llm_usage`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.main import app
from src.services import auth
from src.services.llm_usage import MemoryLedger, UsageEvent, use_ledger

S9, S10 = "9" * 32, "a" * 32  # session_id: 32 ký tự hex (G6-12)

PASSWORDS = {"sre1": "sre1-pass-123", "lead1": "lead1-pass-123"}


@pytest.fixture(scope="module")
def hashes():
    return {u: auth.hash_password(p) for u, p in PASSWORDS.items()}


@pytest.fixture
def ledger(monkeypatch, hashes):
    s = get_settings()
    for user, h in hashes.items():
        monkeypatch.setattr(s, f"auth_{user}_password_hash", h)
    monkeypatch.setattr(s, "session_secret", "test-secret-" + "x" * 32)
    monkeypatch.setattr(s, "llm_daily_budget_usd", 0.5)
    with use_ledger(MemoryLedger()) as led:
        yield led


@pytest.fixture
async def clients(ledger):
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


async def test_both_roles_read_summary(ledger, clients):
    now = datetime.now(UTC)
    ledger.add(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, component="rca", at=now - timedelta(minutes=5),
                          cost_usd=0.003, input_tokens=2000, output_tokens=300, incident_id="inc-1",
                          request_id="inc-1:1", latency_ms=4000))
    ledger.add(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, component="chat", at=now - timedelta(minutes=1),
                          cost_usd=0.002, session_id="s1", request_id="q1", username="sre1", latency_ms=2000))
    for user in ("sre1", "lead1"):
        r = await clients[user].get("/api/v1/finops/summary")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["days"] == 7 and len(body["by_day"]) == 7 and body["storage"] == "memory"
        assert body["totals"]["cost_usd"] == pytest.approx(0.005) and body["totals"]["calls"] == 2
        assert body["budget"]["daily_budget_usd"] == 0.5
        assert body["top_incidents"][0]["incident_id"] == "inc-1"
        assert body["chat_by_user"] == [{"username": "sre1", "cost_usd": 0.002, "questions": 1, "calls": 1}]


async def test_days_param(clients):
    r = await clients["sre1"].get("/api/v1/finops/summary", params={"days": 30})
    assert r.status_code == 200 and len(r.json()["by_day"]) == 30
    for bad in (0, 32, "x"):
        r = await clients["sre1"].get("/api/v1/finops/summary", params={"days": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_requires_login(clients):
    r = await clients["anon"].get("/api/v1/finops/summary")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


async def test_chat_request_is_recorded_under_chat_scope(ledger, clients, monkeypatch):
    """Route `/chat` mở scope chat: lượt gọi model trong câu hỏi mang session + người hỏi + id câu hỏi."""
    from src.api import routes
    from src.services import llm_usage

    class FakeAgent:
        async def astream(self, inputs, stream_mode):
            llm_usage.record(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, cost_usd=0.001))
            yield "updates", {"finalize": {"response": "ok", "tool_trace": [], "cost_usd": 0.001, "stage": "finalize"}}

    monkeypatch.setattr(routes, "agent", FakeAgent())
    r = await clients["lead1"].post("/api/v1/chat", json={"message": "incident nào đang mở?", "session_id": S9})
    assert r.status_code == 200, r.text
    # G5-17: bản stream chạy graph trong task riêng, scope vẫn theo vào.
    r = await clients["sre1"].post("/api/v1/chat/stream", json={"message": "còn gì?", "session_id": S10})
    assert r.status_code == 200 and "event: final" in r.text
    first, second = ledger.events(datetime.now(UTC) - timedelta(minutes=1), datetime.now(UTC) + timedelta(minutes=1))
    assert (first.component, first.session_id, first.username) == ("chat", S9, "lead1") and first.request_id
    assert (second.component, second.session_id, second.username) == ("chat", S10, "sre1")
    assert second.request_id != first.request_id
