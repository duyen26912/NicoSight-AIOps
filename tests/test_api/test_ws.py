"""G3-20: cookie authentication, origin checks and read-only realtime delivery."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.api import ws
from src.config import get_settings
from src.main import app
from src.models.auth import User
from src.models.incident import Alert
from src.services.auth import SESSION_COOKIE, create_session
from src.services.events import get_event_hub
from src.services.incident_service import IncidentService


@pytest.fixture
def session_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "session_secret", "ws-test-" + "s" * 32)
    monkeypatch.setattr(settings, "auth_sre1_password_hash", "configured")
    monkeypatch.setattr(settings, "auth_lead1_password_hash", "configured")
    return settings


@pytest.mark.parametrize("role,username", [("sre", "sre1"), ("lead", "lead1")])
def test_ws_session_receives_created_updated_without_client_commands(session_settings, role, username):
    token = create_session(User(username=username, role=role))
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, token)
        with client.websocket_connect("/api/v1/ws", headers={"origin": "http://testserver"}) as socket:
            assert socket.receive_json() == {"type": "ready"}
            service = IncidentService()
            result = service.ingest(Alert(source="alertmanager", dedup_key="ws-1", name="HighLatency"))
            created = socket.receive_json()
            assert created["type"] == "incident.created" and created["incident_id"] == result.incident.id
            service.start_diagnosis(result.incident.id, "test")
            assert socket.receive_json()["type"] == "incident.updated"
    assert not get_event_hub()._subscribers


@pytest.mark.parametrize("token", [None, "forged", "expired"])
def test_ws_rejects_missing_forged_expired_cookie(session_settings, token):
    if token == "expired":
        token = create_session(User(username="sre1", role="sre"), now=0)
    with TestClient(app) as client:
        if token:
            client.cookies.set(SESSION_COOKIE, token)
        with pytest.raises(WebSocketDisconnect) as rejected:
            with client.websocket_connect("/api/v1/ws"):
                pytest.fail("unauthenticated WebSocket accepted")
        assert rejected.value.code == 1008


@pytest.mark.parametrize("origin", ["https://attacker.example", "null", "http://[malformed"])
def test_ws_rejects_cross_origin_even_with_valid_cookie(session_settings, origin):
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session(User(username="sre1", role="sre")))
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/v1/ws", headers={"origin": origin}):
                pytest.fail("cross-origin WebSocket accepted")


def test_ws_forwarded_dashboard_origin_and_session_revocation(session_settings, monkeypatch):
    monkeypatch.setattr(ws, "HEARTBEAT_SECONDS", 0.01)
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session(User(username="sre1", role="sre")))
        with client.websocket_connect(
            "/api/v1/ws", headers={"origin": "https://dashboard.example", "x-forwarded-host": "dashboard.example"}
        ) as socket:
            assert socket.receive_json()["type"] == "ready"
            assert socket.receive_json()["type"] == "heartbeat"
            monkeypatch.setattr(session_settings, "auth_sre1_password_hash", "")
            with pytest.raises(WebSocketDisconnect) as closed:
                socket.receive_json()
            assert closed.value.code == 1008


def test_ws_does_not_accept_commands(session_settings):
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session(User(username="sre1", role="sre")))
        with client.websocket_connect("/api/v1/ws") as socket:
            socket.receive_json()
            socket.send_json({"type": "proposal.approve", "proposal_id": "p_1"})
            with pytest.raises(WebSocketDisconnect) as closed:
                socket.receive_json()
            assert closed.value.code == 1008


def test_ws_rapid_disconnects_cleanup_pending_tasks_and_subscribers(session_settings):
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session(User(username="sre1", role="sre")))
        for _ in range(20):
            with client.websocket_connect("/api/v1/ws") as socket:
                assert socket.receive_json()["type"] == "ready"
        assert not get_event_hub()._subscribers
