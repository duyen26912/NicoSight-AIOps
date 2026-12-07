"""POST /alerts/alertmanager, POST /alerts/pagerduty, GET /incidents (US01-S1/S3/S5)."""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from src.api.deps import current_user
from src.datasources.base import EdgeSample
from src.evidence.topology import build_service_graph
from src.hitl.audit import AuditLog, set_audit_log
from src.main import app
from src.models.auth import User
from src.services.incident_service import IncidentService, get_incident_service
from tests.test_evidence.test_topology import LIVE_EDGES

ROUTING_KEY = "R" * 32
T0 = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def am_alert(alertname, service, status="firing", at=T0, fingerprint=None, severity="critical", signal="errors", **labels):
    return {
        "status": status,
        "labels": {"alertname": alertname, "service": service, "severity": severity, "signal": signal, **labels},
        "annotations": {"summary": f"{service} {alertname}"},
        "startsAt": _iso(at),
        "endsAt": _iso(at + timedelta(minutes=3)) if status == "resolved" else "0001-01-01T00:00:00Z",
        "generatorURL": "http://prometheus/graph",
        "fingerprint": fingerprint or f"fp-{alertname}-{service}",
    }


def am_webhook(*alerts):
    return {"version": "4", "status": "firing", "receiver": "aiops-webhook", "groupKey": "{}:{}", "alerts": list(alerts)}


def pd_event(action="trigger", dedup_key="pd-1", source="paymentservice", severity="critical", at=T0, **payload):
    ev = {"routing_key": ROUTING_KEY, "event_action": action}
    if dedup_key is not None:
        ev["dedup_key"] = dedup_key
    if action == "trigger":
        ev["payload"] = {"summary": f"{source} lỗi thanh toán", "source": source, "severity": severity,
                         "timestamp": _iso(at), **payload}
    return ev


@pytest.fixture
def service():
    graph = build_service_graph([EdgeSample(c, s, float(n)) for c, s, n in LIVE_EDGES])
    svc = IncidentService(topology_provider=lambda: graph, window=timedelta(minutes=10), topology_cache_seconds=0)
    app.dependency_overrides[get_incident_service] = lambda: svc
    yield svc
    app.dependency_overrides.pop(get_incident_service, None)


@pytest_asyncio.fixture
async def api(service, webhook_auth):
    # G5-04: xem chi tiết incident cần user đăng nhập; Bearer chỉ dùng cho webhook.
    app.dependency_overrides[current_user] = lambda: User(username="sre1", role="sre")
    set_audit_log(AuditLog())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=webhook_auth) as ac:
        yield ac
    app.dependency_overrides.pop(current_user, None)
    set_audit_log(None)


# ---------------- Alertmanager ----------------
async def test_alertmanager_alert_creates_incident(api):
    r = await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    assert r.status_code == 200
    assert r.json()["results"][0]["outcome"] == "created"
    incs = (await api.get("/api/v1/incidents")).json()
    assert len(incs) == 1
    inc = incs[0]
    assert inc["status"] == "new" and inc["severity"] == "critical" and inc["services"] == ["paymentservice"]
    detail = (await api.get(f"/api/v1/incidents/{inc['id']}")).json()
    assert detail["alerts"][0]["name"] == "ServiceErrorRateHigh"
    assert detail["alerts"][0]["source"] == "alertmanager"


async def test_alert_storm_on_adjacent_services_groups_into_one_incident(api):
    # payment lỗi → checkout lỗi → frontend lỗi: lan theo cạnh của topology
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(
        am_alert("ServiceErrorRateHigh", "paymentservice"),
        am_alert("ServiceErrorRateHigh", "checkoutservice", at=T0 + timedelta(seconds=30)),
        am_alert("FrontendHTTP5xxRateHigh", "frontend", at=T0 + timedelta(seconds=60)),
    ))
    incs = (await api.get("/api/v1/incidents")).json()
    assert len(incs) == 1
    assert incs[0]["services"] == ["paymentservice", "checkoutservice", "frontend"]


async def test_unrelated_service_or_late_alert_opens_new_incident(api):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    # emailservice không kề paymentservice
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(
        am_alert("ServiceLatencyP99High", "emailservice", at=T0 + timedelta(minutes=1), signal="latency")))
    # cùng service nhưng ngoài cửa sổ 10 phút
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(
        am_alert("ServiceTrafficDrop", "paymentservice", at=T0 + timedelta(minutes=30), signal="traffic")))
    assert len((await api.get("/api/v1/incidents")).json()) == 3


async def test_alertmanager_repeat_is_deduplicated_and_resolve_closes(api):
    a = am_alert("ServiceErrorRateHigh", "paymentservice")
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(a))
    r = await api.post("/api/v1/alerts/alertmanager", json=am_webhook(a))  # repeat_interval gửi lại
    assert r.json()["results"][0]["outcome"] == "updated"
    assert len((await api.get("/api/v1/alerts")).json()) == 1
    r = await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice", status="resolved")))
    assert r.json()["results"][0]["outcome"] == "resolved"
    inc = (await api.get("/api/v1/incidents")).json()[0]
    assert inc["status"] == "resolved" and inc["resolved_at"]
    assert (await api.get("/api/v1/incidents?status=new")).json() == []


async def test_kube_state_metrics_alert_maps_to_boutique_deployment(api):
    a = am_alert("KubePodCrashLooping", "kps-kube-state-metrics", namespace="boutique",
                 pod="cartservice-574c7f4cdd-tpbmw", container="server")
    r = await api.post("/api/v1/alerts/alertmanager", json=am_webhook(a))
    assert r.json()["results"][0]["service"] == "cartservice"


async def test_alerts_list_keeps_alertname_for_infra_make_alerts(api):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    row = (await api.get("/api/v1/alerts")).json()[0]
    for key in ("received_at", "status", "severity", "service", "alertname"):
        assert key in row


async def test_unknown_incident_404(api):
    assert (await api.get("/api/v1/incidents/inc-nope")).status_code == 404


# ---------------- PagerDuty Events API v2 ----------------
async def test_pagerduty_trigger_accepted_with_pagerduty_response(api):
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event())
    assert r.status_code == 202
    assert r.json() == {"status": "success", "message": "Event processed", "dedup_key": "pd-1"}
    inc = (await api.get("/api/v1/incidents")).json()[0]
    assert inc["services"] == ["paymentservice"]


async def test_pagerduty_trigger_without_dedup_key_gets_generated_key(api):
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event(dedup_key=None))
    assert r.status_code == 202
    key = r.json()["dedup_key"]
    assert key
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event(action="resolve", dedup_key=key))
    assert r.status_code == 202
    assert (await api.get("/api/v1/incidents")).json()[0]["status"] == "resolved"


@pytest.mark.parametrize(
    ("event", "needle"),
    [
        ({"event_action": "trigger"}, "routing_key"),
        (pd_event() | {"routing_key": "short"}, "routing_key"),
        (pd_event() | {"event_action": "escalate"}, "event_action"),
        ({k: v for k, v in pd_event().items() if k != "payload"}, "payload"),
        (pd_event(severity="fatal"), "severity"),
        (pd_event() | {"payload": {"summary": "x", "severity": "info"}}, "source"),
        (pd_event() | {"payload": {"summary": "x" * 1025, "source": "a", "severity": "info"}}, "summary"),
        (pd_event(action="resolve", dedup_key=None), "dedup_key"),
        (pd_event(action="acknowledge", dedup_key=None), "dedup_key"),
    ],
)
async def test_pagerduty_invalid_events_rejected(api, event, needle):
    r = await api.post("/api/v1/alerts/pagerduty", json=event)
    assert r.status_code == 400
    body = r.json()
    assert body["status"] == "invalid event"
    assert any(needle in e for e in body["errors"]), body
    assert (await api.get("/api/v1/incidents")).json() == []


async def test_pagerduty_non_json_body_rejected(api):
    r = await api.post("/api/v1/alerts/pagerduty", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["status"] == "invalid event"


async def test_pagerduty_dedup_by_dedup_key(api):
    await api.post("/api/v1/alerts/pagerduty", json=pd_event())
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(severity="warning"))
    alerts = (await api.get("/api/v1/alerts")).json()
    assert len(alerts) == 1 and alerts[0]["severity"] == "warning"
    assert len((await api.get("/api/v1/incidents")).json()) == 1


async def test_pagerduty_acknowledge_then_resolve(api):
    await api.post("/api/v1/alerts/pagerduty", json=pd_event())
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event(action="acknowledge"))
    assert r.status_code == 202
    assert (await api.get("/api/v1/alerts")).json()[0]["acknowledged"] is True
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(action="resolve"))
    inc = (await api.get("/api/v1/incidents")).json()[0]
    assert inc["status"] == "resolved"
    kinds = [e["kind"] for e in (await api.get(f"/api/v1/incidents/{inc['id']}")).json()["timeline"]]
    assert kinds == ["incident_opened", "alert_firing", "alert_acknowledged", "alert_resolved", "incident_resolved"]


async def test_pagerduty_resolve_unknown_key_is_ignored(api):
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event(action="resolve", dedup_key="never-seen"))
    assert r.status_code == 202
    assert (await api.get("/api/v1/incidents")).json() == []


async def test_pagerduty_routing_key_allowlist(api, monkeypatch):
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "pagerduty_routing_keys", "A" * 32)
    r = await api.post("/api/v1/alerts/pagerduty", json=pd_event())
    assert r.status_code == 400 and any("routing_key" in e for e in r.json()["errors"])


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"source": "boutique/checkoutservice"}, "checkoutservice"),
        ({"source": "checkoutservice.boutique.svc.cluster.local"}, "checkoutservice"),
        ({"source": "cartservice-574c7f4cdd-tpbmw"}, "cartservice"),
        ({"source": "k3s-node-1", "component": "paymentservice"}, "paymentservice"),
        ({"source": "x", "component": "y", "custom_details": {"service": "frontend"}}, "frontend"),
    ],
)
async def test_pagerduty_service_mapping(api, payload, expected):
    ev = pd_event()
    ev["payload"] |= payload
    await api.post("/api/v1/alerts/pagerduty", json=ev)
    assert (await api.get("/api/v1/alerts")).json()[0]["service"] == expected


# ---------------- gom chéo nguồn (tiêu chí xong của S5) ----------------
async def test_pagerduty_and_alertmanager_same_fault_share_one_incident(api):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(source="paymentservice", at=T0 + timedelta(seconds=40)))
    # alert lan sang checkoutservice (kề payment) từ Alertmanager cũng vào cùng incident
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(
        am_alert("ServiceErrorRateHigh", "checkoutservice", at=T0 + timedelta(seconds=70))))
    incs = (await api.get("/api/v1/incidents")).json()
    assert len(incs) == 1
    detail = (await api.get(f"/api/v1/incidents/{incs[0]['id']}")).json()
    assert {a["source"] for a in detail["alerts"]} == {"alertmanager", "pagerduty"}
    assert detail["services"] == ["paymentservice", "checkoutservice"]


async def test_incident_resolves_only_when_alerts_from_both_sources_resolve(api):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(at=T0 + timedelta(seconds=10)))
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(action="resolve"))
    assert (await api.get("/api/v1/incidents")).json()[0]["status"] == "new"
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice", status="resolved")))
    assert (await api.get("/api/v1/incidents")).json()[0]["status"] == "resolved"


async def test_same_dedup_key_in_different_sources_is_not_merged(api):
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice", fingerprint="k1")))
    await api.post("/api/v1/alerts/pagerduty", json=pd_event(dedup_key="k1"))
    assert len((await api.get("/api/v1/alerts")).json()) == 2


def test_alertmanager_keeps_generator_url_g6_17():
    """G6-17: generatorURL được lưu để web mở đúng biểu thức của rule; thiếu thì None."""
    from src.api.alerts import AMAlert, alert_from_alertmanager

    a = alert_from_alertmanager(AMAlert.model_validate(am_alert("HighErrorRate", "cartservice")))
    assert a.generator_url == "http://prometheus/graph"
    raw = am_alert("HighErrorRate", "cartservice")
    raw.pop("generatorURL")
    assert alert_from_alertmanager(AMAlert.model_validate(raw)).generator_url is None


async def test_timeline_uses_alert_times_not_webhook_receipt_g6_17(api):
    """G6-17 (G): mốc alert_firing / incident_opened = starts_at, alert_resolved / incident_resolved = ends_at."""
    await api.post("/api/v1/alerts/alertmanager", json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice")))
    await api.post("/api/v1/alerts/alertmanager",
                   json=am_webhook(am_alert("ServiceErrorRateHigh", "paymentservice", status="resolved")))
    inc_id = (await api.get("/api/v1/incidents")).json()[0]["id"]
    at = {e["kind"]: e["at"] for e in (await api.get(f"/api/v1/incidents/{inc_id}")).json()["timeline"]}
    start, end = _iso(T0), _iso(T0 + timedelta(minutes=3))
    assert at["incident_opened"].replace("+00:00", "Z") == start
    assert at["alert_firing"].replace("+00:00", "Z") == start
    assert at["alert_resolved"].replace("+00:00", "Z") == end
    assert at["incident_resolved"].replace("+00:00", "Z") == end
