"""MVP-26: gom alert theo chuỗi gọi (bench b1, finding F1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.datasources.base import EdgeSample
from src.evidence.grouping import MAX_HOPS, call_distance, find_incident, relation
from src.evidence.known_topology import known_edges
from src.evidence.topology import build_service_graph
from src.models.incident import Alert
from src.services.incident_service import IncidentService

GRAPH = build_service_graph([EdgeSample(c, s, requests=10.0) for c, s in known_edges()])
T0 = datetime(2026, 11, 18, 6, 59, 52, tzinfo=UTC)


def test_call_distance_follows_one_direction_only():
    assert call_distance("frontend", "paymentservice", GRAPH) == 2  # frontend → checkout → payment
    assert call_distance("paymentservice", "frontend", GRAPH) == 2  # ngược chiều (payment bị gọi bởi ...)
    assert call_distance("checkoutservice", "paymentservice", GRAPH) == 1
    assert call_distance("frontend", "redis-cart", GRAPH) == 2  # frontend → cart → redis
    # anh em: cùng được checkout gọi, không gọi nhau
    assert call_distance("emailservice", "paymentservice", GRAPH) is None
    assert call_distance("adservice", "currencyservice", GRAPH) is None


def test_relation_unknowns_fall_back_to_time_only():
    assert relation(None, ["paymentservice"], GRAPH) == MAX_HOPS
    assert relation("paymentservice", [], GRAPH) == MAX_HOPS
    assert relation("paymentservice", ["checkoutservice"], None) == MAX_HOPS
    assert relation("newservice", ["paymentservice"], GRAPH) == MAX_HOPS
    assert relation("paymentservice", ["paymentservice", "emailservice"], GRAPH) == 0


def _alert(service: str, at: datetime, name: str = "ServiceLatencyP99High") -> Alert:
    return Alert(source="alertmanager", dedup_key=f"{name}-{service}", name=name, service=service, starts_at=at,
                 received_at=at)


def test_b1_c02_frontend_two_hops_away_joins_payment_incident():
    # b1 c02: incident mở bởi alert pod của payment; latency frontend + checkout đến cùng batch, frontend trước.
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0)
    first = svc.ingest(_alert("paymentservice", T0, "ContainerOOMKilled"))
    t = T0 + timedelta(seconds=81)
    r_frontend = svc.ingest(_alert("frontend", t))
    r_checkout = svc.ingest(_alert("checkoutservice", t))
    assert r_frontend.outcome == "grouped" and r_checkout.outcome == "grouped"
    assert len(svc.list_incidents()) == 1
    assert first.incident.services == ["paymentservice", "frontend", "checkoutservice"]


def test_sibling_service_still_opens_its_own_incident():
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0)
    svc.ingest(_alert("paymentservice", T0, "ServiceErrorRateHigh"))
    r = svc.ingest(_alert("emailservice", T0 + timedelta(minutes=1)))
    assert r.outcome == "created" and len(svc.list_incidents()) == 2


def test_two_candidates_pick_closest_then_earliest():
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0)
    pay = svc.ingest(_alert("paymentservice", T0, "ServiceErrorRateHigh")).incident
    email = svc.ingest(_alert("emailservice", T0 + timedelta(seconds=5), "ServiceErrorRateHigh")).incident
    # checkout kề cả hai (1 bước) → bằng nhau, chọn incident mở sớm hơn (payment), không phải incident mới nhất
    r = svc.ingest(_alert("checkoutservice", T0 + timedelta(seconds=30)))
    assert r.incident.id == pay.id != email.id
    # payment lại cháy alert khác: cùng service (0 bước) với incident payment
    r2 = svc.ingest(_alert("paymentservice", T0 + timedelta(seconds=40), "PodRestarting"))
    assert r2.incident.id == pay.id


def test_find_incident_respects_window():
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0)
    inc = svc.ingest(_alert("paymentservice", T0)).incident
    late = T0 + timedelta(minutes=11)
    assert find_incident("frontend", late, [inc], GRAPH, timedelta(minutes=10)) is None
    assert find_incident("frontend", T0 + timedelta(minutes=9), [inc], GRAPH, timedelta(minutes=10)) is inc


# ---------------- G6-21: alert đến trễ sau khi incident đã đóng ----------------
def _executed(svc: IncidentService, service: str, at: datetime):
    """Incident của `service` được khắc phục xong lúc `at` (HITL: executed → resolved) khi alert vẫn còn cháy."""
    inc = svc.ingest(_alert(service, at - timedelta(minutes=2), "ServiceErrorRateHigh")).incident
    svc.apply_proposal_event(inc.id, "resolved", "execution_finished", "rollout_undo: executed")
    svc._incidents[inc.id].resolved_at = at  # đồng hồ thật của apply_proposal_event → mốc của test
    return inc


def test_late_alert_same_service_attaches_to_resolved_incident_without_reopening():
    # bd2 c02: rollout_undo xong 09:45:06, FrontendErrorBudgetBurn frontend bắt đầu 09:46:13 → trước đây incident mới
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=timedelta(minutes=3))
    inc = _executed(svc, "frontend", T0)
    r = svc.ingest(_alert("frontend", T0 + timedelta(seconds=67), "FrontendErrorBudgetBurn"))
    assert r.outcome == "grouped" and r.incident.id == inc.id  # "grouped": API không tự chẩn đoán lại
    assert r.incident.status == "resolved" and len(svc.list_incidents()) == 1
    assert "đến sau khi incident đã đóng" in r.incident.timeline[-1].message


def test_late_alert_adjacent_attaches_two_hops_does_not():
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=timedelta(minutes=3))
    inc = _executed(svc, "productcatalogservice", T0)
    assert svc.ingest(_alert("frontend", T0 + timedelta(minutes=1))).incident.id == inc.id  # frontend → catalog
    # catalog + frontend trong incident; paymentservice cách frontend 2 bước, không kề → incident mới
    svc2 = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=timedelta(minutes=3))
    _executed(svc2, "frontend", T0)
    r = svc2.ingest(_alert("paymentservice", T0 + timedelta(minutes=1)))
    assert r.outcome == "created"


def test_late_alert_after_grace_or_grace_off_opens_new_incident():
    for grace, at in ((timedelta(minutes=3), T0 + timedelta(minutes=4)), (timedelta(0), T0 + timedelta(seconds=30))):
        svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=grace)
        inc = _executed(svc, "frontend", T0)
        r = svc.ingest(_alert("frontend", at, "FrontendErrorBudgetBurn"))
        assert r.outcome == "created" and r.incident.id != inc.id


def test_late_alert_needs_topology_and_service():
    for provider, service in ((lambda: None, "frontend"), (lambda: GRAPH, None), (lambda: GRAPH, "newservice")):
        svc = IncidentService(topology_provider=provider, topology_cache_seconds=0, late_grace=timedelta(minutes=3))
        _executed(svc, "frontend", T0)
        alert = _alert("frontend", T0 + timedelta(seconds=30), "Other")
        alert.service = service
        assert svc.ingest(alert).outcome == "created"


def test_open_incident_wins_over_resolved_one():
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=timedelta(minutes=3))
    pay = svc.ingest(_alert("paymentservice", T0 - timedelta(minutes=1), "ServiceErrorRateHigh")).incident
    email = _executed(svc, "emailservice", T0)  # email là anh em của payment → incident riêng
    assert email.id != pay.id
    # checkout kề cả payment (đang mở) lẫn email (vừa đóng) → vào incident đang mở
    r = svc.ingest(_alert("checkoutservice", T0 + timedelta(seconds=30)))
    assert r.incident.id == pay.id and r.incident.is_open


def test_late_alert_resolving_does_not_notify_resolved_twice():
    notices = []
    svc = IncidentService(topology_provider=lambda: GRAPH, topology_cache_seconds=0, late_grace=timedelta(minutes=3),
                          notify=notices.extend)
    inc = _executed(svc, "frontend", T0)
    first = svc.ingest(_alert("frontend", T0 - timedelta(minutes=2), "ServiceErrorRateHigh"))  # cập nhật, vẫn cháy
    late = svc.ingest(_alert("frontend", T0 + timedelta(seconds=67), "FrontendErrorBudgetBurn")).alert
    before = [n.kind for n in notices].count("resolved")
    for a in (first.alert, late):
        svc.ingest(a.model_copy(update={"status": "resolved", "ends_at": T0 + timedelta(minutes=5)}), "resolve")
    assert [n.kind for n in notices].count("resolved") == before
    assert svc.get_incident(inc.id).status == "resolved"
