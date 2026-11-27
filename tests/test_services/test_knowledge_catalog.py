"""G4-14: xem kho tri thức (tổng quan, lý do reject + số lần trích, runbook) và Team Lead thu hồi lý do reject.

Phần đầu không cần DB. Phần sau dùng Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).
"""

from __future__ import annotations

import asyncio
import re

import psycopg
import pytest
from psycopg import errors

from scripts import ingest_knowledge as ik
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.proposal import ProposalCreate
from src.models.rca import Citation, RCAResult
from src.services import vector_store as vs
from src.services.db import AuditRepository, IncidentRepository, ProposalRepository
from src.services.incident_service import IncidentService
from src.services.knowledge_catalog import KnowledgeCatalog, KnowledgeError, _split_chunk
from src.services.rejection_memory import RejectionMemory
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer, run_diag

REASON = "Restart không giúp: OOM do memory limit quá thấp, cần tăng limit (ngoài allowlist)"
WHY = "Đã tăng memory limit, restart giờ hợp lệ trở lại"


# ---------------- không DB ----------------
def test_split_chunk_returns_intro_and_section_body():
    content = "# Tiêu đề\n\nMở đầu.\n\n## Cần xem\n\n- dòng 1\n- dòng 2\n"
    assert _split_chunk(content) == ("Mở đầu.", "- dòng 1\n- dòng 2")
    assert _split_chunk("chỉ có nội dung") == ("", "chỉ có nội dung")


def test_no_database_means_unavailable_but_role_check_still_audited():
    audit = AuditLog()
    cat = KnowledgeCatalog(None, audit)
    with pytest.raises(KnowledgeError) as e:
        cat.summary()
    assert (e.value.status, e.value.code) == (503, "KNOWLEDGE_UNAVAILABLE")
    with pytest.raises(KnowledgeError) as e:
        cat.retract("rej-x", "sre1", "sre", WHY)
    assert e.value.code == "ROLE_FORBIDDEN" and e.value.audited
    with pytest.raises(KnowledgeError) as e:
        cat.retract("rej-x", "lead1", "lead", WHY)
    assert e.value.code == "KNOWLEDGE_UNAVAILABLE"
    assert [(r.actor, r.outcome, r.detail["code"]) for r in audit.records()] == [
        ("sre1", "blocked", "ROLE_FORBIDDEN"), ("lead1", "blocked", "KNOWLEDGE_UNAVAILABLE")]


# ---------------- Postgres thật ----------------
class World:
    """Postgres thật: reject một proposal (G4-10) → memory có `rej-…`; catalog + audit cùng DB."""

    def __init__(self, db):
        self.db = db
        self.incidents = IncidentService(repository=IncidentRepository(db))
        self.audit = AuditLog(repository=AuditRepository(db))
        self.proposals = ProposalService(incidents=_IncidentServiceGateway(self.incidents),
                                         store=ProposalRepository(db), audit=self.audit, executor=FakeExecutor(),
                                         runner=lambda fn: fn(), memory=RejectionMemory(db))
        self.catalog = KnowledgeCatalog(db, self.audit)

    def incident(self, key: str, service="paymentservice", citations=()) -> str:
        inc = self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name="ContainerMemoryNearLimit",
                                          service=service)).incident
        gen = self.incidents.start_diagnosis(inc.id, "test").generation
        self.incidents.finish_diagnosis(inc.id, gen, RCAResult(
            incident_id=inc.id, mode="live", uncertain_reason="insufficient_sources", citations=list(citations)))
        self.incidents.set_diagnosis_status(inc.id, gen, "uncertain")
        return inc.id

    def cited(self, inc_id: str, finished_at: str, *refs: str) -> str:
        """Incident có RCA đã lưu trích `refs` (ghi thẳng bảng incidents: mỗi incident một dòng riêng)."""
        rca = RCAResult(incident_id=inc_id, mode="live", uncertain_reason="insufficient_sources",
                        citations=[_cite(r) for r in refs], finished_at=finished_at)
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO incidents (id, data, rca) VALUES (%s, '{}'::jsonb, %s::jsonb)",
                         (inc_id, rca.model_dump_json()))
        return inc_id

    def reject(self, inc_id: str, action="rollout_restart", target="paymentservice", replicas=None,
               reason=REASON) -> str:
        p = self.proposals.create(inc_id, ProposalCreate(action=action, target=target, replicas=replicas), "sre1",
                                  "sre")
        self.proposals.submit(p.id, "sre1", "sre")
        self.proposals.reject(p.id, "lead1", "lead", reason)
        return f"rej-{p.id}"


@pytest.fixture
def world(persistence_db) -> World:
    return World(persistence_db)


def _cite(ref: str) -> Citation:
    return Citation(source="rejection", ref=ref, title="t", excerpt="e", location=f"proposal:{ref[4:]}")


def test_rejections_list_counts_citations_and_filters(world):
    rej_pay = world.reject(world.incident("a"))
    rej_front = world.reject(world.incident("b", service="frontend"), action="scale", target="frontend", replicas=3,
                             reason="Đang có đợt tải giả lập, không scale")
    cited_1 = world.cited("inc-c1", "2026-11-26T01:00:00Z", rej_pay)
    cited_2 = world.cited("inc-c2", "2026-11-26T02:00:00Z", rej_pay, rej_front[:-1] + "x")

    page = world.catalog.rejections()
    assert page.total == 2 and {i.id for i in page.items} == {rej_pay, rej_front}
    pay = next(i for i in page.items if i.id == rej_pay)
    assert (pay.status, pay.reason, pay.action, pay.target, pay.rejected_by, pay.requester) == (
        "active", REASON, "rollout_restart", "paymentservice", "lead1", "sre1")
    assert (pay.cited_count, pay.last_cited_incident_id, pay.last_cited_at.hour) == (2, cited_2, 2)
    assert cited_1 != cited_2
    assert pay.proposal_id and pay.incident_id and pay.retraction is None
    front = next(i for i in page.items if i.id == rej_front)
    assert (front.cited_count, front.replicas, front.service) == (0, 3, "frontend")

    assert [i.id for i in world.catalog.rejections(service="frontend").items] == [rej_front]
    assert [i.id for i in world.catalog.rejections(action="rollout_restart").items] == [rej_pay]
    assert world.catalog.rejections(rejected_by="lead2").total == 0
    two = world.catalog.rejections(limit=1)
    assert (two.total, len(two.items), two.limit) == (2, 1, 1)
    assert world.catalog.rejections(limit=1, offset=1).items[0].id != two.items[0].id


def test_retract_is_append_only_audited_and_hidden_from_agent(world, persistence_urls):
    rej = world.reject(world.incident("a"))
    item = world.catalog.retract(rej, "lead1", "lead", f"  {WHY}  ")
    assert item.status == "retracted" and item.retraction.retracted_by == "lead1" and item.retraction.reason == WHY
    rec = [r for r in world.audit.records() if r.action == "knowledge.retract"][-1]
    assert (rec.actor, rec.target, rec.outcome, rec.detail["reason"]) == ("lead1", rej, "ok", WHY)
    assert rec.detail["rejection"]["service"] == "paymentservice"
    assert world.audit.verify() is None

    # Bản gốc vẫn còn nguyên (chỉ thêm).
    with world.db.transaction() as conn:
        assert conn.execute("SELECT content FROM rejection_reasons WHERE id = %s", (rej,)).fetchone()[0].endswith(
            REASON)
    assert [i.id for i in world.catalog.rejections(status="retracted").items] == [rej]
    assert world.catalog.rejections(status="active").total == 0
    s = world.catalog.summary()
    assert (s.rejections_active, s.rejections_retracted) == (0, 1)

    # Agent không còn thấy: khớp có cấu trúc lẫn tìm theo từ khoá.
    store = vs.KnowledgeStore(world.db)
    assert store.rejections(["paymentservice"]) == []
    assert store.search("memory limit restart", sources=["rejection"]).hits == []


def test_retract_twice_conflicts_and_blocked_attempts_are_committed(world):
    rej = world.reject(world.incident("a"))
    world.catalog.retract(rej, "lead1", "lead", WHY)
    for args, code in [((rej, "lead1", "lead", WHY), "ALREADY_RETRACTED"),
                       ((rej, "sre1", "sre", WHY), "ROLE_FORBIDDEN"),
                       ((rej, "lead1", "lead", " x "), "VALIDATION_ERROR"),
                       (("rej-khong-co", "lead1", "lead", WHY), "NOT_FOUND"),
                       ((rej, "lead1", "lead", "giống re2-ob-0004"), "KNOWLEDGE_LEAK")]:
        with pytest.raises(KnowledgeError) as e:
            world.catalog.retract(*args)
        assert e.value.code == code and e.value.audited
    # Lần bị chặn được commit (không bị rollback cùng lỗi), lần thành công chỉ một.
    recs = [(r.outcome, r.detail.get("code")) for r in world.audit.records() if r.action == "knowledge.retract"]
    assert recs == [("ok", None), ("blocked", "ALREADY_RETRACTED"), ("blocked", "ROLE_FORBIDDEN"),
                    ("blocked", "VALIDATION_ERROR"), ("blocked", "NOT_FOUND"), ("blocked", "KNOWLEDGE_LEAK")]
    with world.db.transaction() as conn:
        assert conn.execute("SELECT count(*) FROM rejection_retractions").fetchone()[0] == 1


def test_runtime_cannot_change_or_remove_retractions(world, persistence_urls):
    rej = world.reject(world.incident("a"))
    world.catalog.retract(rej, "lead1", "lead", WHY)
    for stmt in ("UPDATE rejection_retractions SET reason = 'sửa lại'", "DELETE FROM rejection_retractions",
                 "TRUNCATE rejection_retractions", f"DELETE FROM rejection_reasons WHERE id = '{rej}'"):
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn, pytest.raises(
                errors.InsufficientPrivilege):
            conn.execute(stmt)
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn, pytest.raises(errors.CheckViolation):
        conn.execute("INSERT INTO rejection_retractions (rejection_id, retracted_by, reason) VALUES (%s, %s, %s)",
                     (world.reject(world.incident("b")), "lead1", "trùng re2-ob-0004"))


def test_retracted_reason_no_longer_reaches_next_live_diagnosis(world):
    rej = world.reject(world.incident("a"))
    store = vs.KnowledgeStore(world.db)
    seen: list[str] = []

    def answer(m):
        ids = re.findall(r"\[(rej-[^\]]+)\]", m[1]["content"])
        seen.extend(ids)
        return good_answer(m, references=ids)

    rca = asyncio.run(run_diag(ScriptedLLM(answer), config=LLM, mode="live", knowledge=store))
    assert seen == [rej] and [c.ref for c in rca.citations] == [rej]

    world.catalog.retract(rej, "lead1", "lead", WHY)
    seen.clear()
    llm = ScriptedLLM(lambda m: good_answer(m, references=[rej]))  # LLM cố trích ID cũ vẫn bị Verifier bỏ
    rca = asyncio.run(run_diag(llm, config=LLM, mode="live", knowledge=store))
    assert rej not in llm.calls[0][1]["content"] and REASON not in llm.calls[0][1]["content"]
    assert rca.citations == []


def test_summary_and_runbooks_read_ingested_knowledge(world, persistence_urls):
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        ik.ingest_runbooks(conn, ik.load_runbooks(), vs.HashEmbedder())
        conn.commit()
    world.reject(world.incident("a"))
    s = world.catalog.summary()
    by = {x.source: x for x in s.sources}
    n = len(ik.load_runbooks())
    assert (by["runbook"].count, by["runbook"].with_vector, by["train_incident"].count) == (n, n, 0)
    assert (by["rejection"].count, by["rejection"].with_vector, s.rejections_active) == (1, 0, 1)
    assert s.runbook_documents == len(list(ik.RUNBOOK_DIR.glob("rb-*.md"))) and s.embedding_models == ["hash-1536"]
    assert s.last_ingest_at is not None and s.train_breakdown == []

    books = world.catalog.runbooks()
    assert [b.id for b in books] == sorted(p.stem for p in ik.RUNBOOK_DIR.glob("rb-*.md"))
    oom = next(b for b in books if b.id == "rb-02-memory-oom")
    assert oom.title == "Memory leak và OOMKilled" and oom.with_vector and "mem" in oom.fault_type
    assert [x.section for x in oom.sections] == list(ik.SECTIONS.values())

    detail = world.catalog.runbook("rb-02-memory-oom#phan-biet")  # nhận cả ID citation
    assert detail is not None and detail.source == "knowledge/runbooks/rb-02-memory-oom.md"
    assert detail.intro.startswith("Memory của container") and "OOMKilled" in detail.sections[2].body
    assert not detail.sections[0].body.startswith("#")
    text = (ik.RUNBOOK_DIR / "rb-02-memory-oom.md").read_text(encoding="utf-8")
    for sec in detail.sections:
        assert sec.body in text and f"## {sec.heading}" in detail.markdown
    assert world.catalog.runbook("rb-404-khong-co") is None and world.catalog.runbook("../etc") is None


def test_summary_train_breakdown_by_dataset_and_fault(world, persistence_urls):
    """Tab "Sự cố Train" (G4-15): số thẻ theo (bộ, loại lỗi), tổng khớp count của nguồn train_incident."""
    cards = ik.load_train_cards()
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        ik.ingest_train_cards(conn, cards, vs.HashEmbedder())
        conn.commit()
    s = world.catalog.summary()
    total = next(x for x in s.sources if x.source == "train_incident").count
    expected: dict[tuple[str, str], int] = {}
    for c in cards:
        key = (c.metadata["dataset"], c.metadata["fault"])
        expected[key] = expected.get(key, 0) + 1
    got = [(b.dataset, b.fault) for b in s.train_breakdown]
    assert got == sorted(expected) and {k: b.count for k, b in zip(got, s.train_breakdown)} == expected
    assert sum(b.count for b in s.train_breakdown) == total == len(cards)
    assert all(b.with_vector == b.count for b in s.train_breakdown)
    assert {b.dataset for b in s.train_breakdown} == set(ik.TRAIN_DATASETS)
