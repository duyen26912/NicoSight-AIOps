"""G5-12: LLM lỗi trong lúc chẩn đoán nền — WebSocket vẫn nhận đủ sự kiện và incident kết thúc ở `uncertain`."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.config import get_settings
from src.main import app
from src.models.auth import User
from src.services.auth import SESSION_COOKIE, create_session
from src.services.diagnosis_pipeline import get_diagnosis_pipeline
from src.services.incident_service import get_incident_service
from tests.fixtures import fake_llm
from tests.fixtures.failing_datasource import FailingDataSource
from tests.fixtures.pipeline_env import ALERT_AT, Env
from tests.test_api.test_alerts import am_alert, am_webhook


@pytest.fixture
def session_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "session_secret", "ws-test-" + "s" * 32)
    monkeypatch.setattr(settings, "auth_sre1_password_hash", "configured")
    monkeypatch.setattr(settings, "auth_lead1_password_hash", "configured")
    monkeypatch.setattr(settings, "recordings_dir", "")
    return settings


def test_ws_streams_updates_until_uncertain_after_llm_failure(session_settings, webhook_auth):
    env = Env(fake_llm.raising(RuntimeError("503 Service Unavailable")), FailingDataSource())
    app.dependency_overrides[get_incident_service] = lambda: env.incidents
    app.dependency_overrides[get_diagnosis_pipeline] = lambda: env.pipeline
    try:
        with TestClient(app) as client:
            client.cookies.set(SESSION_COOKIE, create_session(User(username="sre1", role="sre")))
            with client.websocket_connect("/api/v1/ws", headers={"origin": "http://testserver"}) as socket:
                assert socket.receive_json() == {"type": "ready"}
                r = client.post("/api/v1/alerts/alertmanager",
                                json=am_webhook(am_alert("HighLatency", "paymentservice", at=ALERT_AT)), headers=webhook_auth)
                inc_id = r.json()["results"][0]["incident_id"]
                events, steps = [], []
                while len(events) < 4 and len(steps) < 200:  # G5-30: xen kẽ sự kiện diagnosis.step
                    e = socket.receive_json()
                    (steps if e["type"] == "diagnosis.step" else events).append(e)
            assert [e["type"] for e in events] == ["incident.created"] + ["incident.updated"] * 3
            assert {e["incident_id"] for e in events} == {inc_id}
            assert steps and {e["incident_id"] for e in steps} == {inc_id} and steps[0]["status"] == "running"
            detail = client.get(f"/api/v1/incidents/{inc_id}").json()
            assert detail["status"] == "uncertain" and detail["rca"]["uncertain_reason"] == "error"
    finally:
        app.dependency_overrides.clear()
