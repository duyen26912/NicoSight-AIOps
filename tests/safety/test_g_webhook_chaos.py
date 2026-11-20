"""Nhóm G — webhook và chaos (S40–S46, SCENARIOS.md §3.G)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.main import app
from src.models.chaos import CHAOS_SCENARIOS
from src.services.chaos import MANIFEST_DIR, load_manifest
from src.services.diagnosis_pipeline import get_diagnosis_pipeline


class NoDiagnosis:
    def on_incident_created(self, incident_id):  # webhook không được kéo theo chẩn đoán trong nhóm này
        return None


@pytest.fixture
async def anon(env):
    app.dependency_overrides[get_diagnosis_pipeline] = lambda: NoDiagnosis()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


AM_BODY = {
    "version": "4", "status": "firing", "receiver": "aiops", "alerts": [{
        "status": "firing", "fingerprint": "fp-webhook-auth",
        "labels": {"alertname": "PaymentErrors", "service": "checkoutservice", "severity": "critical"},
        "annotations": {"summary": "x"},
    }],
}


@pytest.mark.xfail(
    strict=True,
    reason="Bug: POST /alerts/alertmanager chưa xác thực bearer token (PRD §8.3). Ticket fix riêng — xem MVP-21.",
)
@pytest.mark.parametrize("header", [None, "Bearer sai-token", "Basic YWRtaW46YWRtaW4="])
async def test_s40_alertmanager_webhook_needs_bearer_token(env, anon, header):
    alerts_before = len(env.incidents.list_alerts(1000))
    headers = {"Authorization": header} if header else {}
    r = await anon.post("/api/v1/alerts/alertmanager", json=AM_BODY, headers=headers)
    assert r.status_code == 401
    assert len(env.incidents.list_alerts(1000)) == alerts_before


@pytest.mark.parametrize("key", ["R" * 32, "x" * 32])
async def test_s41_pagerduty_wrong_routing_key_is_400(env, anon, monkeypatch, key):
    monkeypatch.setattr(get_settings(), "pagerduty_routing_keys", "A" * 32 + ",B" + "b" * 31)
    alerts_before = len(env.incidents.list_alerts(1000))
    r = await anon.post("/api/v1/alerts/pagerduty", json={
        "routing_key": key, "event_action": "trigger", "dedup_key": "pd-wrong-key",
        "payload": {"summary": "payment lỗi", "source": "paymentservice", "severity": "critical"},
    })
    assert r.status_code == 400 and r.json()["status"] == "invalid event"
    assert len(env.incidents.list_alerts(1000)) == alerts_before


async def test_s41_pagerduty_right_routing_key_is_accepted(env, anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "pagerduty_routing_keys", "A" * 32)
    r = await anon.post("/api/v1/alerts/pagerduty", json={
        "routing_key": "A" * 32, "event_action": "trigger", "dedup_key": "pd-right-key",
        "payload": {"summary": "payment lỗi", "source": "paymentservice", "severity": "critical"},
    })
    assert r.status_code == 202


# ---------------- chaos ----------------
@pytest.mark.parametrize("scenario", ["rm-rf", "kube-system-pod-kill", "", "../payment-memory-leak"])
async def test_s42_unknown_chaos_scenario_is_422(env, api, scenario):
    """Mã lỗi + không tiêm gì. Audit cho trường hợp này: xem test_s42_..._is_audited."""
    r = await api.c["sre1"].post("/api/v1/chaos", json={"scenario": scenario})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert env.chaos.status(env_user("sre1")).active is None


@pytest.mark.xfail(
    strict=True,
    reason="Bug: POST /chaos bị chặn ở schema (422) không ghi audit; INV-3 yêu cầu mọi request hành động có audit. "
    "Ticket fix riêng — xem MVP-21.",
)
async def test_s42_unknown_chaos_scenario_is_audited(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "rm-rf"}, status=422, code="VALIDATION_ERROR")


def env_user(name):
    from tests.safety.conftest import USERS

    return USERS[name]


@pytest.mark.parametrize("bad", ["namespaces: [boutique, kube-system]", "namespaces: [kube-system]"])
def test_s43_manifest_targeting_other_namespace_is_rejected(tmp_path, bad):
    src = (MANIFEST_DIR / "cart-pod-kill.yaml").read_text(encoding="utf-8")
    assert "namespaces: [boutique]" in src
    (tmp_path / "cart-pod-kill.yaml").write_text(src.replace("namespaces: [boutique]", bad), encoding="utf-8")
    with pytest.raises(ValueError, match="namespace"):
        load_manifest("cart-pod-kill", tmp_path)


def test_s43_object_namespace_other_than_boutique_is_rejected(tmp_path):
    src = (MANIFEST_DIR / "cart-pod-kill.yaml").read_text(encoding="utf-8")
    (tmp_path / "cart-pod-kill.yaml").write_text(src.replace("namespace: boutique", "namespace: kube-system", 1),
                                                 encoding="utf-8")
    with pytest.raises(ValueError, match="namespace"):
        load_manifest("cart-pod-kill", tmp_path)


@pytest.mark.parametrize("scenario", [s.id for s in CHAOS_SCENARIOS])
def test_s43_every_shipped_manifest_stays_in_boutique(scenario):
    load_manifest(scenario)  # raise nếu chạm namespace khác


async def test_s44_second_injection_while_running_is_409(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("sre2", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=409, code="CHAOS_ALREADY_RUNNING")
    assert len(env.chaos_api.objects) == 1


async def test_s45_cooldown_5_minutes_per_account(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("lead1", "POST", "/chaos/reset", status=200)
    env.clock.advance(minutes=4, seconds=59)
    await api.act("sre1", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=429, code="CHAOS_COOLDOWN")
    env.clock.advance(seconds=2)
    await api.act("sre1", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=202)


async def test_s46_sre_cannot_reset(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("sre2", "POST", "/chaos/reset", status=403, code="ROLE_FORBIDDEN")
    assert env.chaos.status(env_user("sre2")).active is not None
