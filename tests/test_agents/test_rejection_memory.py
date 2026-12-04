"""G4-10: reject → lý do vào memory (kho tri thức, nguồn rejection) → lần chẩn đoán live sau cùng service trích lại."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest

from src.agents.diagnose import DiagnoseConfig, InvestigationContext
from src.agents.tools import rag
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.proposal import Proposal, ProposalCreate
from src.models.rca import RCAResult
from src.services.db import AuditRepository, IncidentRepository, ProposalRepository
from src.services.incident_service import IncidentService
from src.services.rejection_memory import RejectionMemory, build_record
from src.services.vector_store import KnowledgeHit, KnowledgeStore, postmortem_hit
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer, run_diag

REASON = "Restart không giúp: OOM do memory limit quá thấp, cần tăng limit (ngoài allowlist)"
AT = datetime(2026, 11, 27, 3, 0, tzinfo=UTC)


# ---------------- bản ghi ----------------
def test_build_record_carries_incident_action_and_conclusion():
    p = Proposal(incident_id="inc-1", action="scale", target="paymentservice", replicas=2, created_by="agent",
                 requester="sre1", reject_reason=f"  {REASON}  ")
    rca = RCAResult(incident_id="inc-1", mode="live", uncertain_reason="insufficient_sources")
    rec = build_record(p, rca.model_copy(update={"root_cause": "paymentservice", "fault_type": "mem"}),
                       rejected_by="lead1", at=AT)
    assert rec.id == f"rej-{p.id}" and rec.source == f"proposal:{p.id}"
    assert "scale về 2 replica" in rec.content and "inc-1" in rec.content and REASON in rec.content
    m = rec.metadata
    assert (m["service"], m["target"], m["action"], m["replicas"], m["root_cause"], m["fault_type"]) == (
        "paymentservice", "paymentservice", "scale", 2, "paymentservice", "mem")
    assert (m["rejected_by"], m["requester"], m["reason"]) == ("lead1", "sre1", REASON)
    # Không có kết luận: service = target.
    assert build_record(p, None, rejected_by="lead1", at=AT).metadata["service"] == "paymentservice"


class FakeMemory:
    def __init__(self, status="saved"):
        self.status, self.records = status, []

    def save(self, record):
        self.records.append(record)
        return self.status


class Gateway:
    def __init__(self, rca=None):
        self.rca = rca

    def incident_status(self, incident_id):
        return "awaiting_approval"

    def apply_proposal_event(self, *a):
        pass

    def incident_rca(self, incident_id):
        return self.rca


def _rejected(memory, rca=None):
    audit = AuditLog()
    svc = ProposalService(audit=audit, executor=FakeExecutor(), incidents=Gateway(rca), memory=memory,
                          runner=lambda fn: fn())
    p = svc.create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    svc.submit(p.id, "sre1", "sre")
    return svc.reject(p.id, "lead1", "lead", REASON), audit


@pytest.mark.parametrize("status", ["saved", "error", "skipped_leak"])
def test_reject_writes_memory_and_audits_status(status):
    mem = FakeMemory(status)
    p, audit = _rejected(mem)
    assert p.status == "rejected"  # memory lỗi không làm hỏng quyết định reject
    assert [r.id for r in mem.records] == [f"rej-{p.id}"]
    rec = [r for r in audit.records() if r.action == "proposal.reject"][-1]
    assert rec.outcome == "ok" and rec.detail["memory"] == {"id": f"rej-{p.id}", "status": status}


def test_blocked_reject_writes_no_memory():
    mem = FakeMemory()
    svc = ProposalService(audit=AuditLog(), executor=FakeExecutor(), incidents=Gateway(), memory=mem,
                          runner=lambda fn: fn())
    p = svc.create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    svc.submit(p.id, "sre1", "sre")
    with pytest.raises(Exception):  # noqa: B017 - SRE không được reject (ROLE_FORBIDDEN)
        svc.reject(p.id, "sre2", "sre", REASON)
    with pytest.raises(Exception):  # noqa: B017 - thiếu lý do
        svc.reject(p.id, "lead1", "lead", " ")
    assert mem.records == []


# ---------------- tra lại khi chẩn đoán ----------------
def _hit(service="paymentservice") -> KnowledgeHit:
    p = Proposal(id="p_old", incident_id="inc-old", action="rollout_restart", target=service, created_by="agent",
                 reject_reason=REASON)
    r = build_record(p, None, rejected_by="lead1", at=AT)
    return KnowledgeHit(id=r.id, kind="rejection", source=r.source, title=r.title, content=r.content, score=1.0,
                        metadata=r.metadata)


class MemoryStore:
    """Kho giả: chỉ có memory live."""

    def __init__(self):
        self.asked: list[list[str]] = []

    def rejections(self, services, limit=5):
        self.asked.append(list(services))
        return [_hit()] if "paymentservice" in services else []

    def postmortems(self, services, *, exclude="", limit=3):  # G5-29.1: thay incident resolved (kết luận AI)
        return [postmortem_hit("inc-prev", 1, {"root_cause": "OOM lặp lại", "remediation": "restart", "outcome": "ok"},
                               {"use": True, "service": "paymentservice", "fault_type": "mem",
                                "remediation": "effective"}, "sre1", AT)]

    async def asearch(self, query, k=5, sources=None):
        from src.services.vector_store import SearchResult

        return SearchResult([], "none")


async def test_live_prompt_has_rejection_and_citation_survives_verifier():
    store = MemoryStore()
    rej_id = _hit().id
    llm = ScriptedLLM(lambda m: good_answer(m, references=[rej_id]))
    rca = await run_diag(llm, mode="live", knowledge=store)
    user = llm.calls[0][1]["content"]
    assert "Đề xuất khắc phục từng bị Team Lead từ chối" in user and f"[{rej_id}]" in user and REASON in user
    assert "[pm-inc-prev]" in user  # post-mortem SRE đã xác nhận cùng service (G5-29.1)
    assert store.asked and ROOT_CAUSE in store.asked[0]
    cite = [c for c in rca.citations if c.source == "rejection"]
    assert [c.ref for c in cite] == [rej_id] and REASON in cite[0].excerpt


async def test_replay_never_reads_live_memory():
    store = MemoryStore()
    llm = ScriptedLLM(lambda m: good_answer(m, references=[_hit().id]))
    rca = await run_diag(llm, mode="replay", knowledge=store)
    assert store.asked == []
    assert "từng bị Team Lead từ chối" not in llm.calls[0][1]["content"]
    assert rca.citations == []  # ID rej-… không tra được trong lượt replay → Verifier bỏ


async def test_recall_disabled_when_rag_off():
    ds = FakeDataSource()
    ctx = InvestigationContext(ds=ds, window=ds.window(), graph=None, top5=[], ledger=None, alerts=[],
                               config=DiagnoseConfig(model="x", use_rag=False), mode="live", knowledge=MemoryStore())
    assert await rag.recall_live_memory(ctx, ["paymentservice"]) == ([], [])


# ---------------- end-to-end với Postgres thật ----------------
def test_reject_then_next_live_diagnosis_cites_reason(persistence_db):
    """Reject thật (role backend aiops_runtime, cùng transaction với proposal + audit) → lần chẩn đoán live sau của
    cùng service có lý do trong prompt và trích được (citation nguồn rejection)."""
    import asyncio

    incidents = IncidentService(repository=IncidentRepository(persistence_db))
    audit = AuditLog(repository=AuditRepository(persistence_db))
    proposals = ProposalService(incidents=_IncidentServiceGateway(incidents), store=ProposalRepository(persistence_db),
                                audit=audit, executor=FakeExecutor(), runner=lambda fn: fn(),
                                memory=RejectionMemory(persistence_db))
    inc = incidents.ingest(Alert(source="alertmanager", dedup_key="g410", name="ContainerMemoryNearLimit",
                                 service="paymentservice")).incident
    gen = incidents.start_diagnosis(inc.id, "test").generation
    incidents.finish_diagnosis(inc.id, gen, RCAResult(incident_id=inc.id, mode="live",
                                                      uncertain_reason="insufficient_sources"))
    incidents.set_diagnosis_status(inc.id, gen, "uncertain")
    p = proposals.create(inc.id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    proposals.submit(p.id, "sre1", "sre")
    proposals.reject(p.id, "lead1", "lead", REASON)

    rec = [r for r in audit.records() if r.action == "proposal.reject"][-1]
    assert rec.detail["memory"] == {"id": f"rej-{p.id}", "status": "saved"}
    with persistence_db.transaction() as conn:
        row = conn.execute("SELECT source_split, metadata->>'incident_id', content FROM rejection_reasons").fetchall()
    assert len(row) == 1 and row[0][0] == "live" and row[0][1] == inc.id and REASON in row[0][2]

    store = KnowledgeStore(persistence_db)  # không embedder: memory live không cần vector
    seen: list[str] = []

    def answer(m):
        ids = re.findall(r"\[(rej-[^\]]+)\]", m[1]["content"])
        seen.extend(ids)
        return good_answer(m, references=ids)

    rca = asyncio.run(run_diag(ScriptedLLM(answer), config=LLM, mode="live", knowledge=store))
    assert seen == [f"rej-{p.id}"]
    assert [(c.source, c.ref) for c in rca.citations] == [("rejection", f"rej-{p.id}")]
    assert REASON in rca.citations[0].excerpt
    # Replay cùng kho: không thấy memory live.
    seen.clear()
    asyncio.run(run_diag(ScriptedLLM(answer), config=LLM, mode="replay", knowledge=store))
    assert seen == []
