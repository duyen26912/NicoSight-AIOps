"""MVP-04 qua HTTP: webhook mở incident → tự chẩn đoán → GET thấy `rca` + đề xuất draft; POST /diagnose."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import current_user
from src.hitl.proposals import get_proposal_service
from src.main import app
from src.models.auth import User
from src.services.diagnosis_pipeline import get_diagnosis_pipeline
from src.services.incident_service import get_incident_service
from tests.test_api.test_alerts import am_alert, am_webhook, pd_event
from tests.test_services.test_diagnosis_pipeline import RESTART, Env, confident, uncertain

SRE, LEAD = User(username="sre1", role="sre"), User(username="lead1", role="lead")


@pytest.fixture
def env():
    e = Env(lambda i: confident(i, RESTART))
    app.dependency_overrides[get_incident_service] = lambda: e.incidents
    app.dependency_overrides[get_diagnosis_pipeline] = lambda: e.pipeline
    app.dependency_overrides[get_proposal_service] = lambda: e.proposals
    app.dependency_overrides[current_user] = lambda: SRE
    yield e
    app.dependency_overrides.clear()


@pytest.fixture
async def api(env, webhook_auth):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=webhook_auth) as ac:
        yield ac


async def test_alertmanager_webhook_diagnoses_new_incident(api, env):
    r = await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("HighLatency", "productcatalogservice")))
    inc_id = r.json()["results"][0]["incident_id"]

    detail = (await api.get(f"/api/v1/incidents/{inc_id}")).json()
    assert detail["status"] == "awaiting_approval"
    assert detail["rca"]["root_cause"] == "productcatalogservice"
    assert detail["root_cause"] == "productcatalogservice" and detail["confidence"] == "high"
    [p] = detail["proposals"]
    assert (p["status"], p["created_by"], p["dry_run"]["ok"]) == ("draft", "agent", True)


async def test_grouped_alert_does_not_start_second_run(api, env):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("HighLatency", "productcatalogservice")))
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("HighErrors", "productcatalogservice")))
    assert len(env.calls) == 1


async def test_pagerduty_webhook_also_diagnoses(api, env):
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event(source="productcatalogservice"))
    assert r.status_code == 202
    assert len(env.calls) == 1


async def test_rediagnose_returns_202_then_result(api, env):
    env.result = uncertain
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("HighLatency", "productcatalogservice")))
    inc_id = env.incidents.list_incidents()[0].id
    assert env.incidents.get_incident(inc_id).status == "uncertain"

    env.result = lambda i: confident(i, RESTART)
    r = await api.post(f"/api/v1/incidents/{inc_id}/diagnose")
    assert r.status_code == 202
    assert r.json() == {"incident_id": inc_id, "status": "diagnosing"}
    assert (await api.get(f"/api/v1/incidents/{inc_id}")).json()["status"] == "awaiting_approval"


async def test_rediagnose_conflict_while_diagnosing(api, env):
    env.pipeline._runner = env.pending.append  # giữ lần chạy đầu ở diagnosing
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("HighLatency", "productcatalogservice")))
    inc_id = env.incidents.list_incidents()[0].id

    r = await api.post(f"/api/v1/incidents/{inc_id}/diagnose")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "INVALID_STATE"


async def test_rediagnose_not_found_and_roles(api, env):
    assert (await api.post("/api/v1/incidents/inc-khong-co/diagnose")).status_code == 404
    app.dependency_overrides[current_user] = lambda: LEAD
    assert (await api.post("/api/v1/incidents/inc-khong-co/diagnose")).status_code == 403
    app.dependency_overrides.pop(current_user)
    assert (await api.post("/api/v1/incidents/inc-khong-co/diagnose")).status_code == 401
