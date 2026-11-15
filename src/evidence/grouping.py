"""Gom alert → incident theo cửa sổ thời gian + kề nhau trên topology (#1).

Bản tối thiểu cho US01 (để chạy E2E S1 và S5). S2 thay/mở rộng: merge incident,
trọng số theo độ tin cậy cạnh, đo fragmentation...

Quy tắc (xác định, không LLM): alert vào một incident đang mở nếu
  1. alert đến trong `window` kể từ alert gần nhất của incident, VÀ
  2. service của alert trùng hoặc kề (vô hướng, 1 bước) với một service đã có
     trong incident trên service graph.
Không có topology, hoặc alert / incident chưa biết service → chỉ xét thời gian
(một cơn bão alert trong cùng cửa sổ coi là một sự cố).
Nhiều incident cùng khớp → chọn incident có alert gần nhất.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from src.evidence.topology import ServiceGraph
from src.models.incident import Incident


def related(service: str | None, incident_services: Iterable[str], graph: ServiceGraph | None) -> bool:
    services = set(incident_services)
    if service is None or not services or graph is None:
        return True
    if service in services:
        return True
    if service not in graph.nodes:
        # service lạ với topology (vd. chưa có traffic): không đủ căn cứ để tách
        return True
    return bool(graph.neighbors(service) & services)


def find_incident(
    service: str | None,
    at: datetime,
    open_incidents: Iterable[Incident],
    graph: ServiceGraph | None,
    window: timedelta,
) -> Incident | None:
    candidates = [
        inc
        for inc in open_incidents
        if inc.status == "open"
        and abs(at - inc.last_alert_at) <= window
        and related(service, inc.services, graph)
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda inc: inc.last_alert_at)
