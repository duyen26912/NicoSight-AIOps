"""MVP-26: gom alert theo chuỗi gọi (bench b1, finding F1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.datasources.base import EdgeSample
from src.evidence.grouping import MAX_HOPS, call_distance, find_incident, relation
from src.evidence.known_topology import ONLINE_BOUTIQUE_EDGES
from src.evidence.topology import build_service_graph
from src.models.incident import Alert
from src.services.incident_service import IncidentService

GRAPH = build_service_graph([EdgeSample(c, s, requests=10.0) for c, s in ONLINE_BOUTIQUE_EDGES])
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
