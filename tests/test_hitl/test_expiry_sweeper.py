"""Luồng quét đề xuất quá hạn (trang Phê duyệt realtime): gọi `expire_due` định kỳ, lỗi không làm chết luồng."""

from __future__ import annotations

import threading
from datetime import timedelta

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.expiry_sweeper import ExpirySweeper, maybe_start_sweeper
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.proposal import ProposalCreate
from src.services import events
from src.services.incident_service import IncidentService


def test_tick_counts_and_swallows_errors():
    assert ExpirySweeper(lambda: [1, 2], 1).tick() == 2

    def boom():
        raise RuntimeError("DB tạm mất")

    assert ExpirySweeper(boom, 1).tick() == 0


def test_thread_runs_until_stopped():
    calls = threading.Event()
    sweeper = ExpirySweeper(lambda: calls.set() or [], 0.01)
    sweeper.start()
    assert calls.wait(2)
    sweeper.stop()
    assert not sweeper._thread.is_alive()


def test_zero_interval_is_off():
    assert maybe_start_sweeper(0) is None


def test_sweep_expires_without_anyone_reading(monkeypatch):
    """Không ai đọc đề xuất / incident: một lượt quét vẫn chuyển pending quá hạn sang expired, đổi incident và phát
    sự kiện WebSocket (badge sidebar + trang Phê duyệt cập nhật ngay)."""
    published = []
    monkeypatch.setattr(events, "publish", lambda kind, incident_id=None, **kw: published.append(kind))
    incidents = IncidentService()
    inc = incidents.ingest(Alert(source="alertmanager", dedup_key="fp1", name="HighMemory",
                                 service="paymentservice")).incident.id
    svc = ProposalService(audit=AuditLog(), executor=FakeExecutor(), incidents=_IncidentServiceGateway(incidents),
                          runner=lambda fn: fn())
    p = svc.create(inc, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    svc.submit(p.id, "sre1", "sre")
    assert incidents.get_incident(inc).status == "awaiting_approval"
    sweeper = ExpirySweeper(svc.expire_due, 5)
    assert sweeper.tick() == 0  # chưa tới hạn
    real = svc._clock
    svc._clock = lambda: real() + timedelta(minutes=16)
    published.clear()
    assert sweeper.tick() == 1
    assert svc.store.get(p.id).status == "expired"
    assert incidents.get_incident(inc).status == "expired"
    assert "proposal.updated" in published and "incident.updated" in published
    assert sweeper.tick() == 0  # không quét lại cái đã hết hạn
