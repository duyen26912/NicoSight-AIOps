"""Bù cạnh thiếu cho topology đo được ở chế độ live, từ call graph khai trong app profile (G4-20).

Vì sao: trace của cluster có lỗ hổng đã biết (với Online Boutique: cartservice, adservice, shippingservice,
redis-cart không có tracing; payment/currency không nối trace context), nên service graph đo được có thể thiếu
cạnh thật và làm propagation path bị đánh "invalid" sai. PRD (mục rủi ro telemetry) chọn: bù cạnh từ call graph
công khai của app và báo path validity của Live riêng.

Chỉ dùng cho live (`diagnose(mode="live")`); replay (RCAEval, có cả Train-Ticket) dùng nguyên graph đo được.
Cạnh nằm ở `known_edges` của `profiles/<name>.yaml`; profile `online-boutique` lấy từ kiến trúc trong README của
GoogleCloudPlatform/microservices-demo, không rút ra từ dữ liệu Dev/Test. Profile `generic` không có cạnh nào.
"""

from __future__ import annotations

from src.app_profile import get_profile
from src.evidence.topology import Edge, ServiceGraph


def known_edges() -> tuple[tuple[str, str], ...]:
    return get_profile().known_edges


def with_known_edges(graph: ServiceGraph) -> ServiceGraph:
    """Bản sao `graph` có thêm cạnh còn thiếu theo app profile (đánh dấu `static=True`)."""
    edges = {k: Edge(e.client, e.server, e.requests, e.failed, e.static) for k, e in graph.edges.items()}
    for c, s in known_edges():
        edges.setdefault((c, s), Edge(c, s, static=True))
    return ServiceGraph(nodes={n for pair in edges for n in pair}, edges=edges, dropped=list(graph.dropped))
