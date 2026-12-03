"""Môi trường pipeline chẩn đoán đầu-cuối cho test độ tin cậy (G5-12): service + pipeline thật, LLM / datasource giả."""

from __future__ import annotations

from datetime import timedelta

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.services.diagnosis_pipeline import DiagnosisPipeline
from src.services.incident_service import IncidentService
from tests.fixtures import fake_llm
from tests.fixtures.failing_datasource import FailingDataSource
from tests.fixtures.fake_datasource import FAULT_AT

# Neo lúc mở incident vào dữ liệu giả (không phụ thuộc đồng hồ thật): cửa sổ phân tích chứa thời điểm lỗi.
ALERT_AT = FAULT_AT + timedelta(minutes=5)


class Env:
    def __init__(self, chat, ds: FailingDataSource, *, timeout_s: float = 20.0):
        self.incidents = IncidentService()
        self.proposals = ProposalService(
            audit=AuditLog(), executor=FakeExecutor(), incidents=_IncidentServiceGateway(self.incidents),
            runner=lambda fn: fn())
        self.chat = chat
        self.pipeline = DiagnosisPipeline(
            self.incidents, self.proposals, lambda: ds,
            diagnose_fn=fake_llm.real_diagnose_fn(chat, timeout_s=timeout_s), runner=lambda fn: fn())

    def run(self, key="g512") -> tuple[str, object]:
        inc_id = self.incidents.ingest(
            Alert(source="alertmanager", dedup_key=key, name="HighLatency", service="paymentservice",
                  starts_at=ALERT_AT)).incident.id
        assert self.pipeline.on_incident_created(inc_id).outcome == "started"
        return inc_id, self.incidents.get_incident(inc_id)
