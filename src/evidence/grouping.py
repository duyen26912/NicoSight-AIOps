"""Gom alert → incident theo cửa sổ thời gian + quan hệ gọi trên topology (#1, MVP-26).

Quy tắc (xác định, không LLM): alert vào một incident đang mở nếu
  1. alert đến trong `window` kể từ alert gần nhất của incident, VÀ
  2. service của alert trùng một service trong incident, hoặc nằm trên cùng chuỗi gọi với nó (gọi tới nó, hoặc
     bị nó gọi, trực tiếp hay gián tiếp) trong tối đa `MAX_HOPS` bước. Service "anh em" (cùng được một service gọi,
     không gọi nhau) không liên quan: lỗi của email không giải thích lỗi của payment.
Không có topology, hoặc alert / incident chưa biết service → chỉ xét thời gian
(một cơn bão alert trong cùng cửa sổ coi là một sự cố).
Nhiều incident cùng khớp → incident gần nhất theo số bước, rồi incident mở sớm nhất (ổn định, không nhảy qua lại).

Vì sao chuỗi gọi chứ không chỉ kề 1 bước (bench b1, MVP-26): lỗi ở payment lan lên checkout rồi frontend; alert của
frontend thường đến cùng lúc với checkout và có thể được xử lý trước. Với luật 1 bước, frontend (cách payment 2 bước)
mở incident thứ hai, rồi alert về sau chia lẫn lộn giữa hai incident.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from src.evidence.topology import ServiceGraph
from src.models.incident import Incident

MAX_HOPS = 3


def call_distance(a: str, b: str, graph: ServiceGraph, max_hops: int = MAX_HOPS) -> int | None:
    """Số bước nhỏ nhất từ a tới b đi theo một hướng (chỉ callee, hoặc chỉ caller); None nếu không trên một chuỗi."""
    if a == b:
        return 0
    for step in (graph.callees, graph.callers):
        frontier, seen = {a}, {a}
        for hop in range(1, max_hops + 1):
            frontier = {n for f in frontier for n in step(f)} - seen
            if b in frontier:
                return hop
            if not frontier:
                break
            seen |= frontier
    return None


def relation(service: str | None, incident_services: Iterable[str], graph: ServiceGraph | None) -> int | None:
    """Khoảng cách gọi nhỏ nhất tới incident (0 = cùng service); None = không liên quan.

    Thiếu dữ liệu để tách (không topology, không service, service lạ với topology) → coi là liên quan ở khoảng cách
    MAX_HOPS (gom theo thời gian, ưu tiên thấp nhất).
    """
    services = set(incident_services)
    if service is None or not services or graph is None:
        return MAX_HOPS
    if service in services:
        return 0
    if service not in graph.nodes:
        # service lạ với topology (vd. chưa có traffic): không đủ căn cứ để tách
        return MAX_HOPS
    hops = [d for t in services if (d := call_distance(service, t, graph)) is not None]
    return min(hops) if hops else None


def related(service: str | None, incident_services: Iterable[str], graph: ServiceGraph | None) -> bool:
    return relation(service, incident_services, graph) is not None


def find_incident(
    service: str | None,
    at: datetime,
    open_incidents: Iterable[Incident],
    graph: ServiceGraph | None,
    window: timedelta,
) -> Incident | None:
    candidates = []
    for inc in open_incidents:
        if not inc.is_open or abs(at - inc.last_alert_at) > window:
            continue
        d = relation(service, inc.services, graph)
        if d is not None:
            candidates.append((d, inc.opened_at, inc.id, inc))
    if not candidates:
        return None
    return min(candidates, key=lambda c: c[:3])[3]
