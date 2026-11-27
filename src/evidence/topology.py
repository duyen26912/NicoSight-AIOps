"""Dựng service graph từ traces; bỏ cạnh giả user → payment/currency khi có caller khác.

Đầu vào là cạnh thô (`EdgeSample`) do datasource trả, ví dụ từ
`traces_service_graph_request_total` của OTel service_graph connector.
Xác định, không LLM.

Hiểu biết riêng về app (service không tracing, cạnh tĩnh) lấy từ app profile (G4-20, `src/app_profile.py`).
Với profile `online-boutique` (mặc định), các lỗ hổng telemetry đã biết của Online Boutique v0.10.7 (CLAUDE.md):

- paymentservice / currencyservice (Node.js) không nối tiếp trace context, nên
  một phần span server của chúng thành root span và connector vẽ cạnh `user → X`.
  Quy tắc (chung cho mọi app): bỏ `user → X` khi X còn caller thật khác. frontend chỉ có caller `user`
  nên được giữ.
- cartservice, adservice, redis-cart, shippingservice không có tracing: chỉ thấy
  qua span client của caller (node ảo, `uninstrumented`). redis-cart chỉ được cartservice gọi, nên
  không bao giờ xuất hiện trong trace; profile thêm cạnh tĩnh cartservice → redis-cart (`static_edges`).
- Node `unknown` hoặc địa chỉ IP là rác của connector, bỏ.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from src.app_profile import get_profile
from src.datasources.base import EdgeSample

ROOT_CLIENT = "user"



def uninstrumented() -> frozenset[str]:
    """Service không phát span của chính mình (chỉ có mặt như node ảo), theo app profile."""
    return get_profile().uninstrumented

_JUNK_NODE = re.compile(r"^(unknown|[0-9.]+(:\d+)?)$")


@dataclass
class Edge:
    client: str
    server: str
    requests: float = 0.0
    failed: float = 0.0
    static: bool = False  # thêm theo hiểu biết về hệ thống, không đo được


@dataclass
class ServiceGraph:
    nodes: set[str] = field(default_factory=set)
    edges: dict[tuple[str, str], Edge] = field(default_factory=dict)
    dropped: list[Edge] = field(default_factory=list)  # cạnh bị bỏ, để giải thích / debug

    def callers(self, service: str) -> set[str]:
        return {c for (c, s) in self.edges if s == service}

    def callees(self, service: str) -> set[str]:
        return {s for (c, s) in self.edges if c == service}

    def neighbors(self, service: str) -> set[str]:
        return self.callers(service) | self.callees(service)

    def has_edge(self, client: str, server: str) -> bool:
        return (client, server) in self.edges

    def is_virtual(self, service: str) -> bool:
        return service in uninstrumented()

    def upstream_closure(self, service: str) -> set[str]:
        """Mọi service gọi tới `service` (bắc cầu), không gồm chính nó và `user`."""
        seen: set[str] = set()
        stack = [service]
        while stack:
            for caller in self.callers(stack.pop()):
                if caller not in seen and caller != ROOT_CLIENT:
                    seen.add(caller)
                    stack.append(caller)
        seen.discard(service)
        return seen

    def to_dict(self) -> dict:
        return {
            "nodes": [{"id": n, "virtual": self.is_virtual(n)} for n in sorted(self.nodes)],
            "edges": [
                {"source": e.client, "target": e.server, "requests": e.requests, "failed": e.failed, "static": e.static}
                for e in sorted(self.edges.values(), key=lambda e: (e.client, e.server))
            ],
        }


def build_service_graph(samples: Iterable[EdgeSample], *, include_root: bool = True) -> ServiceGraph:
    """Làm sạch cạnh thô thành service graph.

    include_root: giữ node `user` và cạnh `user → frontend` (điểm vào của traffic).
    """
    merged: dict[tuple[str, str], Edge] = {}
    for s in samples:
        if _JUNK_NODE.match(s.client) or _JUNK_NODE.match(s.server) or s.client == s.server:
            continue
        if s.requests <= 0 and s.failed <= 0:
            continue
        e = merged.setdefault((s.client, s.server), Edge(s.client, s.server))
        e.requests += s.requests
        e.failed += s.failed

    graph = ServiceGraph()

    # Caller thật (khác user) của từng server.
    real_callers: dict[str, set[str]] = {}
    for c, s in merged:
        if c != ROOT_CLIENT:
            real_callers.setdefault(s, set()).add(c)

    for key, e in merged.items():
        if e.client == ROOT_CLIENT and real_callers.get(e.server):
            graph.dropped.append(e)  # root span giả do mất trace context
            continue
        if e.client == ROOT_CLIENT and not include_root:
            continue
        graph.edges[key] = e

    # Cạnh có thật nhưng không trace nào nhìn thấy (caller cũng không có tracing), theo app profile.
    for c, s in get_profile().static_edges:
        if c in _nodes_of(graph.edges) and (c, s) not in graph.edges:
            graph.edges[(c, s)] = Edge(c, s, static=True)

    graph.nodes = _nodes_of(graph.edges)
    return graph


def _nodes_of(edges: dict[tuple[str, str], Edge]) -> set[str]:
    return {n for pair in edges for n in pair}
