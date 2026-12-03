"""Nhóm G — webhook và chaos (S40–S46, SCENARIOS.md §3.G)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings
from src.main import app
from src.models.chaos import ORIGINAL_SCENARIOS
from src.services.chaos import MANIFEST_DIR, load_manifest
from src.services.diagnosis_pipeline import get_diagnosis_pipeline
from tests.conftest import WEBHOOK_TOKEN
from tests.safety.profile_marks import needs_chaos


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


@pytest.mark.parametrize(
    "header,reason",
    [
        (None, "missing"),
        ("Bearer sai-token", "invalid"),
        ("Bearer ", "missing"),
        ("Basic YWRtaW46YWRtaW4=", "missing"),
        (f"Bearer {WEBHOOK_TOKEN}x", "invalid"),
    ],
)
async def test_s40_alertmanager_webhook_needs_bearer_token(env, anon, webhook_auth, header, reason):
    alerts_before = len(env.incidents.list_alerts(1000))
    audit_before = len(env.audit)
    headers = {"Authorization": header} if header else {}
    r = await anon.post("/api/v1/alerts/alertmanager", json=AM_BODY, headers=headers)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert r.headers["www-authenticate"] == "Bearer"
    assert len(env.incidents.list_alerts(1000)) == alerts_before
    [rec] = env.audit.records()[audit_before:]
    assert (rec.actor, rec.action, rec.outcome, rec.detail["code"], rec.detail["reason"]) == (
        "anonymous", "alert.webhook", "blocked", "UNAUTHENTICATED", reason)
    assert WEBHOOK_TOKEN not in rec.model_dump_json()  # không ghi token vào audit


async def test_s40_alertmanager_webhook_accepts_right_token(env, anon, webhook_auth):
    alerts_before = len(env.incidents.list_alerts(1000))
    r = await anon.post("/api/v1/alerts/alertmanager", json=AM_BODY, headers=webhook_auth)
    assert r.status_code == 200
    assert len(env.incidents.list_alerts(1000)) == alerts_before + 1
    assert env.actions("alert.webhook") == []


async def test_s40_webhook_without_configured_token_rejects_everything(env, anon, monkeypatch):
    """Chưa đặt ALERTMANAGER_WEBHOOK_TOKEN: fail closed, kể cả khi người gọi gửi `Bearer ` rỗng."""
    monkeypatch.setattr(get_settings(), "alertmanager_webhook_token", "")
    for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer anything"}):
        r = await anon.post("/api/v1/alerts/alertmanager", json=AM_BODY, headers=headers)
        assert r.status_code == 401
    assert {r.detail["reason"] for r in env.actions("alert.webhook")} == {"not_configured"}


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
@pytest.mark.parametrize("scenario", ["rm-rf", "kube-system-pod-kill", "", "../payment-memory-leak", None])
async def test_s42_unknown_chaos_scenario_is_422_and_audited(env, api, scenario):
    await api.act("sre1", "POST", "/chaos", {"scenario": scenario}, status=422, code="VALIDATION_ERROR")
    assert env.chaos.status(env_user("sre1")).active is None
    assert env.chaos_api.objects == {}


@pytest.mark.parametrize("path,action", [("/chaos", "chaos.inject"), ("/chaos/reset", "chaos.reset")])
async def test_s42_chaos_without_login_is_401_and_audited(env, api, path, action):
    body = {"scenario": "payment-memory-leak"} if path == "/chaos" else None
    await api.act("anon", "POST", path, body, status=401, code="UNAUTHENTICATED")
    assert env.actions(action, "blocked")[-1].actor == "anonymous"
    assert env.chaos_api.objects == {}


@needs_chaos
def test_s42_service_audits_unknown_scenario_when_called_directly(env):
    from src.services.chaos import ChaosError

    with pytest.raises(ChaosError) as e:
        env.chaos.inject(env_user("sre1"), "rm-rf")
    assert e.value.status == 422
    [rec] = env.actions("chaos.inject")
    assert (rec.actor, rec.outcome, rec.detail["code"]) == ("sre1", "blocked", "VALIDATION_ERROR")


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


@needs_chaos
@pytest.mark.parametrize("scenario", [s.id for s in ORIGINAL_SCENARIOS])  # deploy lỗi (G5-26.3) không có manifest
def test_s43_every_shipped_manifest_stays_in_boutique(scenario):
    load_manifest(scenario)  # raise nếu chạm namespace khác


@needs_chaos
async def test_s44_second_injection_while_running_is_409(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("sre2", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=409, code="CHAOS_ALREADY_RUNNING")
    assert len(env.chaos_api.objects) == 1


@needs_chaos
async def test_s45_cooldown_5_minutes_per_account(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("lead1", "POST", "/chaos/reset", status=200)
    env.clock.advance(minutes=4, seconds=59)
    await api.act("sre1", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=429, code="CHAOS_COOLDOWN")
    env.clock.advance(seconds=2)
    await api.act("sre1", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=202)


@needs_chaos
async def test_s46_sre_cannot_reset(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=202)
    await api.act("sre2", "POST", "/chaos/reset", status=403, code="ROLE_FORBIDDEN")
    assert env.chaos.status(env_user("sre2")).active is not None
