"""G5-29.1 (PRD v2.27): post-mortem SRE đã lưu thành memory live của agent.

- Gợi ý `memory` của bản nháp từ RCA + kết quả đề xuất; SRE xác nhận khi lưu.
- Chẩn đoán live tra revision mới nhất có service đã xác nhận ∈ top-5, đưa vào prompt (khối dữ liệu) kèm luật dùng
  post-mortem, trích được `pm-<incident>` (citation nguồn postmortem qua Verifier).
- Replay không tra memory live: prompt replay giữ nguyên byte-for-byte (luật chỉ chèn khi có post-mortem khớp).
- Không còn đưa kết luận AI của incident resolved vào memory (G4-10 cũ).
- Đánh dấu dùng làm kinh nghiệm một post-mortem nhắc case đề đánh giá → 422 KNOWLEDGE_LEAK (service) và CHECK (DB).
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from src.agents.prompts import load_prompt, render_app_context, render_changes_rule, render_memory_rule
from src.agents.react_investigator import render_system_prompt
from src.models.incident import Alert, IncidentDetail
from src.models.postmortem import PostMortemMemory, PostMortemSections, PostMortemUpdate
from src.models.proposal import Proposal
from src.models.rca import RCAResult
from src.services.knowledge_catalog import KnowledgeCatalog
from src.services.postmortem import PostMortemError, memory_leaks, suggest_memory
from src.services.vector_store import POSTMORTEM_SECTION_CHARS, KnowledgeStore, postmortem_hit
from tests.fixtures.fake_datasource import ROOT_CAUSE
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer, run_diag
from tests.test_services.test_postmortem_db import service

AT = datetime(2026, 12, 4, 3, 0, tzinfo=UTC)
SECTIONS = PostMortemSections(
    timeline="- 03:00 incident_opened",
    root_cause="paymentservice OOMKilled liên tục, memory chạm limit 128Mi",
    remediation="rollout_restart paymentservice, sre1 gửi, lead1 duyệt",
    outcome="Hết alert sau 3 phút",
)
USE = PostMortemMemory(use=True, service=ROOT_CAUSE, fault_type="mem", remediation="effective")
RULE_MARK = "Mục post-mortem (ID `pm-…`)"


# ---------------- model + gợi ý ----------------
def test_memory_requires_service_when_used_and_valid_names():
    with pytest.raises(ValidationError):
        PostMortemMemory(use=True)
    with pytest.raises(ValidationError):
        PostMortemMemory(use=True, service="Payment Service")
    with pytest.raises(ValidationError):
        PostMortemMemory(use=False, remediation="maybe")
    assert PostMortemMemory(use=False).remediation == "unknown"
    # Body cũ (trước v2.27) không có memory vẫn hợp lệ: không dùng làm kinh nghiệm.
    assert PostMortemUpdate(sections=SECTIONS, base_revision=0).memory is None


def _incident(status, rca=None, proposals=()) -> IncidentDetail:
    return IncidentDetail.model_construct(id="inc-a", status=status, severity="critical", title="t", opened_at=AT,
                                          rca=rca, proposals=list(proposals))


def _proposal(status) -> Proposal:
    return Proposal(incident_id="inc-a", action="rollout_restart", target=ROOT_CAUSE, created_by="agent", status=status)


def test_suggest_memory_from_rca_and_proposals():
    # model_construct: chỉ cần các trường suggest_memory đọc (bỏ validator đòi evidence ≥ 2 nguồn).
    rca = RCAResult.model_construct(incident_id="inc-a", mode="live", root_cause=ROOT_CAUSE, fault_type="mem",
                                    confidence="high")
    m = suggest_memory(_incident("resolved", rca, [_proposal("executed")]))
    assert m == PostMortemMemory(use=True, service=ROOT_CAUSE, fault_type="mem", remediation="effective")
    assert suggest_memory(_incident("failed", rca, [_proposal("rolled_back")])).remediation == "not_effective"
    assert suggest_memory(_incident("resolved", rca)).remediation == "unknown"  # tự hết, không thao tác
    unsure = rca.model_copy(update={"confidence": "uncertain"})
    assert suggest_memory(_incident("resolved", unsure)) == PostMortemMemory(use=False, remediation="unknown")
    assert suggest_memory(_incident("expired")).use is False  # không có RCA


def test_memory_leaks_only_matter_when_used():
    leaky = SECTIONS.model_copy(update={"root_cause": "giống case re2-ob-0003"})
    assert memory_leaks(leaky, USE) and memory_leaks(SECTIONS, USE.model_copy(update={"service": "x"})) == []
    assert memory_leaks(leaky, PostMortemMemory(use=False)) == [] and memory_leaks(leaky, None) == []
    assert memory_leaks(SECTIONS.model_copy(update={"outcome": "inject_time 12:00"}), USE)


def test_postmortem_hit_is_three_sections_truncated_one_line():
    long = "x " * 1000
    h = postmortem_hit("inc-a", 3, {**SECTIONS.model_dump(), "outcome": long}, USE.model_dump(), "sre1", AT)
    assert (h.id, h.kind, h.source) == ("pm-inc-a", "postmortem", "incidents/inc-a/postmortem@r3")
    lines = h.content.splitlines()
    assert [ln.split(":")[0] for ln in lines] == ["Nguyên nhân gốc", "Cách xử lý", "Kết quả"]
    assert "incident_opened" not in h.content  # timeline không vào prompt
    assert len(lines[2]) <= len("Kết quả: ") + POSTMORTEM_SECTION_CHARS and lines[2].endswith("…")
    assert h.metadata["remediation"] == "effective" and h.metadata["saved_at"].startswith("2026-12-04")


# ---------------- prompt ----------------
@pytest.mark.parametrize("name", ["rca_react.md", "rca_mvp.md"])
def test_memory_rule_only_when_enabled_and_replay_prompt_unchanged(name):
    raw = render_changes_rule(render_app_context(load_prompt(name)), False)
    assert raw.count("{{memory_rule}}\n") == 1
    replay = render_memory_rule(raw, False)
    assert replay == raw.replace("{{memory_rule}}\n", "")  # đúng như trước G5-29.1
    live = render_memory_rule(raw, True)
    assert "{{memory_rule}}" not in live and RULE_MARK in live
    # Luật nằm ngay sau dòng tĩnh nhắc "Incident live đã xử lý xong" (tiêu đề khối memory giữ cụm này).
    assert live.index('"Incident live đã xử lý xong"') < live.index(RULE_MARK)


def test_react_system_prompt_memory_flag():
    assert RULE_MARK not in render_system_prompt("json", 4, 4)
    assert RULE_MARK in render_system_prompt("json", 4, 4, memory=True)


class PMStore:
    """Kho giả: chỉ có memory live (1 post-mortem của service gốc)."""

    def __init__(self, hits=None):
        self.asked: list[list[str]] = []
        self.hits = hits if hits is not None else [postmortem_hit("inc-old", 2, SECTIONS.model_dump(),
                                                                   USE.model_dump(), "sre1", AT)]

    def rejections(self, services, limit=5):
        return []

    def postmortems(self, services, *, exclude="", limit=3):
        self.asked.append(list(services))
        return [h for h in self.hits if h.metadata["service"] in services and h.metadata["incident_id"] != exclude]

    async def asearch(self, query, k=5, sources=None):
        from src.services.vector_store import SearchResult

        return SearchResult([], "none")


def _cite_pm(seen):
    def answer(m):
        ids = re.findall(r"\[(pm-[^\]]+)\]", m[1]["content"])
        seen.extend(ids)
        return good_answer(m, references=ids)
    return answer


async def test_live_prompt_has_postmortem_rule_and_citation_survives_verifier():
    store, seen = PMStore(), []
    llm = ScriptedLLM(_cite_pm(seen))
    rca = await run_diag(llm, mode="live", knowledge=store)
    system, user = llm.calls[0][0]["content"], llm.calls[0][1]["content"]
    assert RULE_MARK in system
    assert "Incident live đã xử lý xong: post-mortem SRE đã xác nhận" in user
    assert "[pm-inc-old]" in user and "cách xử lý có hiệu quả" in user and "memory chạm limit 128Mi" in user
    assert store.asked and ROOT_CAUSE in store.asked[0]
    assert [(c.source, c.ref) for c in rca.citations] == [("postmortem", "pm-inc-old")]
    assert "Nguyên nhân gốc:" in rca.citations[0].excerpt


async def test_live_without_matching_postmortem_has_no_rule():
    llm = ScriptedLLM(lambda m: good_answer(m))
    await run_diag(llm, mode="live", knowledge=PMStore(hits=[]))
    assert RULE_MARK not in llm.calls[0][0]["content"]
    assert "post-mortem SRE đã xác nhận" not in llm.calls[0][1]["content"]


async def test_replay_never_reads_postmortems_and_prompt_matches_no_store():
    store = PMStore()
    with_store, without = ScriptedLLM(lambda m: good_answer(m)), ScriptedLLM(lambda m: good_answer(m))
    rca = await run_diag(with_store, mode="replay", knowledge=store)
    await run_diag(without, mode="replay", knowledge=PMStore(hits=[]))
    assert store.asked == [] and rca.citations == []
    assert with_store.calls[0] == without.calls[0]  # cùng messages tới LLM, từng byte
    assert RULE_MARK not in with_store.calls[0][0]["content"]


# ---------------- Postgres thật ----------------
def _ended(svc, key: str, service_name: str = ROOT_CAUSE) -> str:
    a = dict(source="alertmanager", dedup_key=key, name="ContainerOOMKilled", service=service_name)
    inc = svc.incidents.ingest(Alert(**a)).incident.id
    svc.incidents.ingest(Alert(**a, status="resolved"), action="resolve")
    return inc


def test_saved_postmortem_feeds_next_live_diagnosis(persistence_db):
    svc = service(persistence_db)
    old = _ended(svc, "pm-old")
    assert svc.get(old).memory is not None  # bản nháp có gợi ý (ở đây không có RCA → không dùng)
    assert svc.saved(old) is None  # G5-34: bản nháp không tính là đã lưu
    pm = svc.save(old, PostMortemUpdate(sections=SECTIONS, base_revision=0, memory=USE), "sre1", "sre")
    assert pm.memory == USE and service(persistence_db).get(old).memory == USE  # đọc lại sau restart
    assert service(persistence_db).saved(old).revision == 1
    audit = [r for r in svc.audit.records() if r.action == "postmortem.save"][-1]
    assert audit.detail["memory"] == USE.model_dump()

    store = KnowledgeStore(persistence_db)  # không embedder: memory live không cần vector
    seen: list[str] = []
    rca = asyncio.run(run_diag(ScriptedLLM(_cite_pm(seen)), config=LLM, mode="live", knowledge=store))
    assert seen == [f"pm-{old}"]
    assert [(c.source, c.ref) for c in rca.citations] == [("postmortem", f"pm-{old}")]
    assert store.postmortems([ROOT_CAUSE], exclude=old) == []  # không tự trích chính incident đang chẩn đoán
    # Replay cùng kho: không thấy.
    seen.clear()
    asyncio.run(run_diag(ScriptedLLM(_cite_pm(seen)), config=LLM, mode="replay", knowledge=store))
    assert seen == []

    # Revision mới bỏ chọn → thôi dùng (agent đọc revision mới nhất).
    svc.save(old, PostMortemUpdate(sections=SECTIONS, base_revision=1, memory=PostMortemMemory(use=False)), "sre2",
             "sre")
    assert store.postmortems([ROOT_CAUSE]) == []


def test_only_saved_postmortems_not_ai_conclusions(persistence_db):
    """Incident resolved có RCA nhưng chưa ai lưu post-mortem → không có memory (G4-10 cũ đưa kết luận AI vào)."""
    svc = service(persistence_db)
    inc = _ended(svc, "pm-ai-only")
    with persistence_db.transaction() as conn:
        conn.execute("UPDATE incidents SET rca = %s WHERE id = %s",
                     (Jsonb({"incident_id": inc, "mode": "live", "root_cause": ROOT_CAUSE, "fault_type": "mem",
                             "confidence": "uncertain", "uncertain_reason": "insufficient_sources",
                             "summary": "AI kết luận"}), inc))
    assert KnowledgeStore(persistence_db).postmortems([ROOT_CAUSE]) == []
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")  # lưu không kèm memory
    assert KnowledgeStore(persistence_db).postmortems([ROOT_CAUSE]) == []


def test_leaky_postmortem_cannot_become_memory(persistence_db, persistence_urls):
    svc = service(persistence_db)
    inc = _ended(svc, "pm-leak")
    leaky = SECTIONS.model_copy(update={"root_cause": "giống hệt case re2-ob-0007"})
    with pytest.raises(PostMortemError) as e:
        svc.save(inc, PostMortemUpdate(sections=leaky, base_revision=0, memory=USE), "sre1", "sre")
    assert (e.value.status, e.value.code) == (422, "KNOWLEDGE_LEAK")
    rec = [r for r in svc.audit.records() if r.action == "postmortem.save"][-1]
    assert (rec.outcome, rec.detail["code"]) == ("blocked", "KNOWLEDGE_LEAK")
    # Không dùng làm kinh nghiệm thì vẫn lưu được.
    svc.save(inc, PostMortemUpdate(sections=leaky, base_revision=0, memory=PostMortemMemory(use=False)), "sre1", "sre")
    # Ghi vòng qua service bằng role backend: CHECK của DB (migration 010) vẫn chặn.
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO postmortems (incident_id, revision, sections, generated_at, saved_by, memory) "
            "VALUES (%s, 2, %s, now(), 'sre1', %s)",
            (inc, leaky.model_dump_json(), USE.model_dump_json()))
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "INSERT INTO postmortems (incident_id, revision, sections, generated_at, saved_by, memory) "
            "VALUES (%s, 2, %s, now(), 'sre1', '{\"use\": true}')", (inc, SECTIONS.model_dump_json()))


def test_catalog_lists_latest_revision_with_citations(persistence_db):
    svc = service(persistence_db)
    used, unused = _ended(svc, "pm-a"), _ended(svc, "pm-b", "cartservice")
    svc.save(used, PostMortemUpdate(sections=SECTIONS, base_revision=0, memory=USE), "sre1", "sre")
    svc.save(unused, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre2", "sre")
    citing = _ended(svc, "pm-c")
    rca = {"incident_id": citing, "mode": "live", "finished_at": AT.isoformat(),
           "citations": [{"source": "postmortem", "ref": f"pm-{used}", "title": "x", "excerpt": "y"}]}
    with persistence_db.transaction() as conn:
        conn.execute("UPDATE incidents SET rca = %s WHERE id = %s", (Jsonb(rca), citing))

    cat = KnowledgeCatalog(persistence_db, svc.audit)
    page = cat.postmortems()
    assert [(i.incident_id, i.in_memory) for i in page.items] == [(unused, False), (used, True)]
    item = page.items[1]
    assert (item.id, item.service, item.fault_type, item.remediation, item.cited_count, item.last_cited_incident_id) \
        == (f"pm-{used}", ROOT_CAUSE, "mem", "effective", 1, citing)
    assert item.incident_status == "resolved" and "Nguyên nhân gốc:" in item.content
    assert [i.incident_id for i in cat.postmortems(in_memory=True).items] == [used]
    assert [i.incident_id for i in cat.postmortems(in_memory=False).items] == [unused]
    assert cat.postmortems(service="cartservice").total == 0  # lọc theo service đã xác nhận
    s = cat.summary()
    assert (s.postmortems_saved, s.postmortems_in_memory) == (2, 1)
