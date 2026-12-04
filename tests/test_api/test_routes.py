from datetime import datetime

import pytest

from src.api.deps import current_user
from src.main import app
from src.models.auth import User

SRE = User(username="sre1", role="sre")
LEAD = User(username="lead1", role="lead")


@pytest.fixture
def as_user():
    """Đăng nhập giả cho agent chat (/chat cần đăng nhập, SRE hoặc Team Lead)."""

    def login(user: User) -> None:
        app.dependency_overrides[current_user] = lambda: user

    yield login
    app.dependency_overrides.pop(current_user, None)


@pytest.mark.asyncio
async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_chat_empty_message(client, as_user):
    as_user(SRE)
    response = await client.post("/api/v1/chat", json={"message": ""})
    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_agent_status(client):
    response = await client.get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    # G5-36: trang Cài đặt hiện stack AI; test chạy không có key nên llm_configured = False.
    assert body["llm_model"] == "gpt-6-luna" and body["embedding_model"] == "text-embedding-3-small"
    assert body["llm_provider"] == "openai" and body["llm_configured"] is False
    assert body["langgraph_version"] and body["langgraph_version"][0].isdigit()
    assert not any("key" in k for k in body)


@pytest.mark.asyncio
@pytest.mark.parametrize("user", [SRE, LEAD])
async def test_chat_returns_tool_calls_cost_and_keeps_session(client, monkeypatch, as_user, user):
    as_user(user)
    from src.api import routes
    from tests.conftest import ScriptedChat, make_test_graph

    chat = ScriptedChat([{"tool_calls": [{"name": "list_services", "args": {}}, {"name": "scale", "args": {}}]},
                         {"answer": "Xong."}, {"answer": "Lần 2."}])
    monkeypatch.setattr(routes, "agent", make_test_graph(chat))
    first = (await client.post("/api/v1/chat", json={"message": "Service nào?"})).json()
    assert first["response"] == "Xong." and first["partial"] is False and first["cost_usd"] == pytest.approx(0.002)
    assert [{k: v for k, v in c.items() if k != "output"} for c in first["tool_calls"]] == [
        {"name": "list_services", "args": {}, "ok": True, "error": None},
        {"name": "scale", "args": {}, "ok": False, "error": "write_forbidden"}]
    assert all(c["output"] for c in first["tool_calls"])  # G5-36
    assert first["analysis"] == "list_services, scale (write_forbidden)"
    second = (await client.post("/api/v1/chat", json={"message": "Tiếp", "session_id": first["session_id"]})).json()
    assert second["session_id"] == first["session_id"]
    assert [m["content"] for m in chat.calls[-1][1:3]] == ["Service nào?", "Xong."]  # nhớ lượt trước


@pytest.mark.asyncio
async def test_chat_without_session_id_gets_own_session(client, monkeypatch, as_user):
    as_user(SRE)
    from src.api import routes
    from tests.conftest import ScriptedChat, make_test_graph

    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedChat([{"answer": "ok"}, {"answer": "ok"}])))
    first = (await client.post("/api/v1/chat", json={"message": "Chào"})).json()
    second = (await client.post("/api/v1/chat", json={"message": "Chào"})).json()
    assert first["session_id"] and second["session_id"] and first["session_id"] != second["session_id"]


@pytest.mark.asyncio
async def test_chat_timeout_returns_partial_answer(client, monkeypatch, as_user):
    import asyncio

    as_user(SRE)
    from src.api import routes
    from src.config import get_settings

    class Slow:
        async def astream(self, *a, **k):
            await asyncio.sleep(5)
            yield "updates", {}

    monkeypatch.setattr(routes, "agent", Slow())
    monkeypatch.setattr(get_settings(), "chat_timeout_s", 0.05)
    r = await client.post("/api/v1/chat", json={"message": "?"})
    assert r.status_code == 200 and r.json()["partial"] is True and "Chưa trả lời kịp" in r.json()["response"]


@pytest.mark.asyncio
async def test_chat_requires_login_and_resume_is_gone(client, as_user):
    assert (await client.post("/api/v1/chat", json={"message": "Chào"})).status_code == 401
    as_user(LEAD)
    resume = {"session_id": "s", "resume": "approve"}
    assert (await client.post("/api/v1/chat/resume", json=resume)).status_code in (404, 405)


@pytest.mark.asyncio
async def test_version(client):
    response = await client.get("/api/v1/version")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"version", "git_sha", "commit_date", "env", "started_at"}
    assert data["version"]
    assert datetime.fromisoformat(data["started_at"]).tzinfo is not None


@pytest.mark.asyncio
async def test_version_reflects_build_and_deploy_env(client, monkeypatch):
    """G4-18: commit / ngày commit nướng lúc build, môi trường do deploy.yml đặt."""
    from src import main

    monkeypatch.setattr(main.settings, "app_version", "sha-abc")
    monkeypatch.setattr(main.settings, "git_sha", "a" * 40)
    monkeypatch.setattr(main.settings, "git_commit_date", "2026-11-27T16:05:00+07:00")
    monkeypatch.setattr(main.settings, "app_env", "testing")
    data = (await client.get("/api/v1/version")).json()
    assert data["version"] == "sha-abc"
    assert data["git_sha"] == "a" * 40
    assert data["commit_date"] == "2026-11-27T16:05:00+07:00"
    assert data["env"] == "testing"


def test_app_env_accepts_testing():
    from src.config import Settings

    assert Settings(app_env="testing").app_env == "testing"
    with pytest.raises(ValueError):
        Settings(app_env="staging")
