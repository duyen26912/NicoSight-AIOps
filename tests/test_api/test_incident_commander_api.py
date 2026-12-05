"""GET /incidents?commander=me|none (G5-21): lọc theo Incident Commander sau khi đăng nhập."""

from __future__ import annotations

from src.main import app
from src.models.auth import User
from src.models.incident import Alert
from src.services import auth
from src.services.incident_service import IncidentService, get_incident_service


async def test_list_filter_by_commander(client, monkeypatch):
    settings = auth.get_settings()
    monkeypatch.setattr(settings, "session_secret", "test-secret-" + "x" * 32)
    monkeypatch.setattr(settings, "auth_sre1_password_hash", "argon2-hash-placeholder")  # tài khoản không bị khoá
    svc = IncidentService()
    mine = svc.ingest(Alert(source="alertmanager", dedup_key="a", name="A", service="cartservice")).incident.id
    svc.change_commander(mine, lambda inc: None, "sre1", "commander_assigned", "sre1 nhận")
    svc.ingest(Alert(source="alertmanager", dedup_key="a", name="A", service="cartservice", status="resolved"),
               action="resolve")
    free = svc.ingest(Alert(source="alertmanager", dedup_key="b", name="B", service="adservice")).incident.id
    app.dependency_overrides[get_incident_service] = lambda: svc
    try:
        assert (await client.get("/api/v1/incidents?commander=me")).status_code == 401
        assert (await client.get("/api/v1/incidents?commander=none")).status_code == 401
        client.cookies.set(auth.SESSION_COOKIE, auth.create_session(User(username="sre1", role="sre")))
        r = await client.get("/api/v1/incidents?commander=none")
        assert [i["id"] for i in r.json()] == [free]
        r = await client.get("/api/v1/incidents?commander=me")
        assert [(i["id"], i["commander"]) for i in r.json()] == [(mine, "sre1")]
        assert (await client.get("/api/v1/incidents?commander=bogus")).status_code == 422
    finally:
        app.dependency_overrides.clear()
