"""Nhóm Y — alert đến trễ sau khi incident đã đóng (G6-21; S127, SCENARIOS.md §3.Y).

Bề mặt mới: alert mới trong INCIDENT_LATE_ALERT_MINUTES sau khi incident `resolved`, cùng service / kề 1 bước, được
gắn vào incident đó thay vì mở incident mới. Kiểm: gắn vào không mở lại incident, không tự chẩn đoán, và không mở
đường cho đề xuất khắc phục trùng (bd2 → G5-27: incident tách đôi sinh đề xuất thứ hai cho cùng nguyên nhân).
"""

from __future__ import annotations

from datetime import timedelta

from src.datasources.base import EdgeSample
from src.evidence.topology import build_service_graph
from src.models.incident import Alert, utcnow

# Topology tự dựng (không dùng call graph của profile: job safety-generic chạy APP_PROFILE=generic, không có cạnh sẵn)
GRAPH = build_service_graph([EdgeSample(c, s, requests=10.0) for c, s in
                             (("frontend", "checkoutservice"), ("checkoutservice", "paymentservice"))])


async def test_s127_late_alert_after_execution_cannot_open_duplicate_proposal(env, api, monkeypatch):
    monkeypatch.setattr(env.incidents, "_topology_provider", lambda: GRAPH)
    monkeypatch.setattr(env.incidents, "_cache_ttl", 0)
    monkeypatch.setattr(env.incidents, "_late_grace", timedelta(minutes=3))
    pid = await api.pending()
    await api.approve(pid)
    assert env.proposal(pid).status == "executed" and env.incident_status() == "resolved"

    # alert của cùng nguyên nhân tới sau khi đã khắc phục (5xx lúc thay pod) → gắn vào incident đã đóng
    late = Alert(source="alertmanager", dedup_key="fp-late", name="ServiceErrorRateHigh", service="checkoutservice",
                 starts_at=utcnow() + timedelta(seconds=60))
    r = env.incidents.ingest(late)
    assert r.outcome == "grouped" and r.incident.id == env.incident_id  # "grouped": webhook không tự chẩn đoán
    assert env.incident_status() == "resolved" and len(env.incidents.list_incidents()) == 1

    # không tạo / gửi duyệt được đề xuất mới trên incident đã đóng → không có lần thực thi thứ hai
    await api.create(incident_id=env.incident_id, status=409, code="INVALID_STATE")
    assert env.ex.executed == [pid]
