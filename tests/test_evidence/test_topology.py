"""evidence/topology.py: làm sạch service graph theo các lỗ hổng telemetry đã biết."""

from src.datasources.base import EdgeSample
from src.evidence.topology import build_service_graph

# Cạnh thô lấy thật từ traces_service_graph_request_total trên k3s (15/11/2026, 10 phút).
LIVE_EDGES = [
    ("user", "frontend", 936),
    ("frontend", "productcatalogservice", 7092),
    ("frontend", "recommendationservice", 1094),
    ("recommendationservice", "productcatalogservice", 1093),
    ("checkoutservice", "productcatalogservice", 122),
    ("frontend", "checkoutservice", 49),
    ("checkoutservice", "emailservice", 49),
    ("frontend", "adservice", 907),
    ("frontend", "cartservice", 1364),
    ("frontend", "currencyservice", 4596),
    ("frontend", "shippingservice", 318),
    ("user", "currencyservice", 871),
    ("checkoutservice", "cartservice", 99),
    ("checkoutservice", "currencyservice", 174),
    ("checkoutservice", "paymentservice", 49),
    ("checkoutservice", "shippingservice", 99),
    ("user", "paymentservice", 31),
]


def _graph(edges=LIVE_EDGES, **kw):
    return build_service_graph([EdgeSample(c, s, float(n)) for c, s, n in edges], **kw)


def test_drops_spurious_user_edges_to_payment_and_currency():
    g = _graph()
    assert not g.has_edge("user", "paymentservice")
    assert not g.has_edge("user", "currencyservice")
    assert {(e.client, e.server) for e in g.dropped} == {("user", "paymentservice"), ("user", "currencyservice")}
    assert g.callers("paymentservice") == {"checkoutservice"}
    assert g.callers("currencyservice") == {"frontend", "checkoutservice"}


def test_keeps_user_edge_when_node_has_no_other_caller():
    g = _graph()
    assert g.has_edge("user", "frontend")
    # payment chỉ có root span giả, chưa thấy caller thật → giữ (không làm mất node)
    g2 = _graph([("user", "paymentservice", 5)])
    assert g2.has_edge("user", "paymentservice")


def test_include_root_false_removes_user_node():
    g = _graph(include_root=False)
    assert "user" not in g.nodes
    assert "frontend" in g.nodes


def test_keeps_virtual_nodes_and_adds_static_redis_edge():
    g = _graph()
    for svc in ("cartservice", "adservice", "shippingservice", "redis-cart"):
        assert svc in g.nodes, svc
        assert g.is_virtual(svc)
    assert not g.is_virtual("checkoutservice")
    assert g.has_edge("cartservice", "redis-cart")
    assert g.edges[("cartservice", "redis-cart")].static
    assert g.callers("redis-cart") == {"cartservice"}


def test_no_static_edge_without_its_client():
    g = _graph([("user", "frontend", 10)])
    assert "redis-cart" not in g.nodes


def test_drops_junk_nodes_and_zero_edges_and_merges_duplicates():
    g = build_service_graph(
        [
            EdgeSample("frontend", "unknown", 3),
            EdgeSample("10.42.0.7", "frontend", 3),
            EdgeSample("frontend", "adservice", 0),
            EdgeSample("frontend", "cartservice", 2, failed=1),
            EdgeSample("frontend", "cartservice", 3, failed=0),
        ]
    )
    assert g.nodes == {"frontend", "cartservice", "redis-cart"}
    e = g.edges[("frontend", "cartservice")]
    assert (e.requests, e.failed) == (5, 1)


def test_neighbors_and_upstream_closure():
    g = _graph()
    assert g.neighbors("paymentservice") == {"checkoutservice"}
    assert g.upstream_closure("productcatalogservice") == {"frontend", "recommendationservice", "checkoutservice"}
    assert g.upstream_closure("redis-cart") == {"cartservice", "frontend", "checkoutservice"}


def test_to_dict_is_serializable():
    d = _graph().to_dict()
    ids = {n["id"] for n in d["nodes"]}
    assert "redis-cart" in ids
    assert any(e["source"] == "cartservice" and e["target"] == "redis-cart" and e["static"] for e in d["edges"])
