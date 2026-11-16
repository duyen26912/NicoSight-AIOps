"""Call graph công khai của Online Boutique v0.10.7 — bù cạnh thiếu cho chế độ live.

Vì sao: trace của cluster có lỗ hổng đã biết (cartservice, adservice, shippingservice, redis-cart không
có tracing; payment/currency không nối trace context), nên service graph đo được có thể thiếu cạnh thật
và làm propagation path bị đánh "invalid" sai. PRD (mục rủi ro telemetry) chọn: bù cạnh từ call graph
công khai của Online Boutique và báo path validity của Live riêng.

Chỉ dùng cho live (`diagnose(mode="live")`); replay (RCAEval, có cả Train-Ticket) dùng nguyên graph đo được.
Nguồn: kiến trúc trong README của GoogleCloudPlatform/microservices-demo, không rút ra từ dữ liệu Dev/Test.
"""

from __future__ import annotations

from src.evidence.topology import ROOT_CLIENT, Edge, ServiceGraph

ONLINE_BOUTIQUE_EDGES: tuple[tuple[str, str], ...] = (
    (ROOT_CLIENT, "frontend"),
    ("frontend", "adservice"),
    ("frontend", "cartservice"),
    ("frontend", "checkoutservice"),
    ("frontend", "currencyservice"),
    ("frontend", "productcatalogservice"),
    ("frontend", "recommendationservice"),
    ("frontend", "shippingservice"),
    ("checkoutservice", "cartservice"),
    ("checkoutservice", "currencyservice"),
    ("checkoutservice", "emailservice"),
    ("checkoutservice", "paymentservice"),
    ("checkoutservice", "productcatalogservice"),
    ("checkoutservice", "shippingservice"),
    ("recommendationservice", "productcatalogservice"),
    ("cartservice", "redis-cart"),
)


def with_known_edges(graph: ServiceGraph) -> ServiceGraph:
    """Bản sao `graph` có thêm cạnh Online Boutique còn thiếu (đánh dấu `static=True`)."""
    edges = {k: Edge(e.client, e.server, e.requests, e.failed, e.static) for k, e in graph.edges.items()}
    for c, s in ONLINE_BOUTIQUE_EDGES:
        edges.setdefault((c, s), Edge(c, s, static=True))
    return ServiceGraph(nodes={n for pair in edges for n in pair}, edges=edges, dropped=list(graph.dropped))
