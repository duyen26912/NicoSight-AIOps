from datetime import datetime

import pytest

from src.api.deps import current_user
from src.main import app
from src.models.auth import User

SRE = User(username="sre1", role="sre")
LEAD = User(username="lead1", role="lead")


@pytest.fixture
def as_user():
    """Đăng nhập giả cho agent chat (G4-21.3: /chat cần đăng nhập, /chat/resume chỉ Team Lead)."""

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


@pytest.mark.asyncio
async def test_chat_without_session_id_gets_own_session(client, monkeypatch, as_user):
    as_user(SRE)
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    final = AgentDecision(thought="t", action="final", enough_data=True, final_answer="ok")
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([final, final])))

    first = (await client.post("/api/v1/chat", json={"message": "Chào"})).json()
    second = (await client.post("/api/v1/chat", json={"message": "Chào"})).json()

    assert first["session_id"] and second["session_id"]
    assert first["session_id"] != second["session_id"]


@pytest.mark.asyncio
async def test_resume_requires_session_id(client, as_user):
    as_user(LEAD)
    response = await client.post("/api/v1/chat/resume", json={"resume": "approve"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_resume_surfaces_second_interrupt(client, monkeypatch, as_user):
    as_user(LEAD)
    from src.api import routes
    from src.models.schemas import AgentDecision
    from tests.conftest import ScriptedReasoner, make_test_graph

    email = AgentDecision(
        thought="gửi", action="tool", tool_name="send_email",
        tool_args={"to": "a@example.com", "subject": "s", "body": "b"},
    )
    monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedReasoner([email, email])))

    first = (await client.post("/api/v1/chat", json={"message": "Gửi 2 email"})).json()
    resumed = await client.post(
        "/api/v1/chat/resume", json={"session_id": first["session_id"], "resume": "approve"}
    )

    assert resumed.status_code == 200
    assert resumed.json()["response"].startswith("[CẦN PHÊ DUYỆT]")


@pytest.mark.asyncio
async def test_chat_requires_login(client):
    assert (await client.post("/api/v1/chat", json={"message": "Chào"})).status_code == 401
    resume = {"session_id": "s", "resume": "approve"}
    assert (await client.post("/api/v1/chat/resume", json=resume)).status_code == 401


@pytest.mark.asyncio
async def test_chat_resume_only_lead(client, as_user):
    """Duyệt tool rủi ro của agent chat là việc của Team Lead: backend chặn SRE, không chỉ giao diện."""
    as_user(SRE)
    resp = await client.post("/api/v1/chat/resume", json={"session_id": "s", "resume": "approve"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"]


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
