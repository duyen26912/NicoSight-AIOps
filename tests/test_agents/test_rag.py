"""G4-08: tool search_knowledge, tra cứu tự động của investigator single, citation trong RCAResult, Verifier kiểm citation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest

from scripts import build_train_cards as btc
from scripts.ingest_knowledge import card_embed_text
from src.agents.diagnose import DiagnoseConfig, InvestigationContext
from src.agents.investigator import parse_run
from src.agents.tools import rag
from src.datasources.replay import ReplayDataSource
from src.evidence.grounding import check_citations, check_grounding
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.rca import RunResult
from src.services.vector_store import KnowledgeHit, SearchResult
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource
from tests.fixtures.rcaeval_case import CASE_ID, make_case
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer, run_diag

RUNBOOK = KnowledgeHit(id="rb-02-memory-oom#trieu-chung", kind="runbook", source="knowledge/runbooks/rb-02-memory-oom.md",
                       title="Memory leak và OOMKilled · Triệu chứng", content="# Memory leak\n\n## Triệu chứng\n\n- OOMKilled",
                       score=0.61, metadata={"fault_type": ["mem"]})


def train_hit(i: int, fault: str = "mem", score: float = 0.9) -> KnowledgeHit:
    content = (f"# Sự cố tập Train re1-ob-{i:04d}: x tại y\n\n## Dấu hiệu ở service gốc\n- memory: tăng rất mạnh (z=+99)\n"
               "- CPU: bình thường\n\n## Service khác bị lệch mạnh nhất\n- a latency: tăng\n\n## Kết luận\nRoot cause: y.")
    return KnowledgeHit(id=f"re1-ob-{i:04d}", kind="train_incident", source=f"rcaeval:re1-ob/re1-ob-{i:04d}",
                        title=f"re1-ob-{i:04d}: {fault} tại y", content=content, score=score,
                        metadata={"fault": fault, "system": "Online Boutique", "service": "y"})


@dataclass
class FakeStore:
    """KnowledgeStore giả: trả hit theo nguồn, ghi lại mọi lần tra. `fail=True` → mô phỏng DB không với tới."""

    train: list[KnowledgeHit] = field(default_factory=lambda: [train_hit(1), train_hit(2, "cpu", 0.8), train_hit(3)])
    runbooks: list[KnowledgeHit] = field(default_factory=lambda: [RUNBOOK])
    fail: bool = False
    calls: list[tuple[str, int, list[str] | None]] = field(default_factory=list)

    async def asearch(self, query, k=5, sources=None):
        self.calls.append((query, k, list(sources) if sources is not None else None))
        if self.fail:
            raise ConnectionError("db down")
        hits = [h for h in self.train + self.runbooks if sources is None or h.kind in sources][:k]
        return SearchResult(hits, "vector", "text-embedding-3-small", input_tokens=50, cost_usd=0.000001)


def make_ctx(ds=None, *, config=LLM, knowledge=None) -> InvestigationContext:
    ds = ds or FakeDataSource()
    w = ds.window()
    graph = build_service_graph(ds.topology(w))
    top5 = rank_suspects(ds, w, graph=graph)
    return InvestigationContext(ds=ds, window=w, graph=graph, top5=top5, ledger=EvidenceLedger(), alerts=[],
                                config=config, knowledge=knowledge)


# ---------------- truy vấn cùng ngôn ngữ với thẻ Train ----------------
def test_signature_query_equals_card_embed_text(tmp_path, monkeypatch):
    """Truy vấn "nếu X là gốc" sinh bằng đúng hàm của thẻ Train: với X = service gốc thật, truy vấn trùng khít phần
    kho đem nhúng của thẻ (bài học G4-07: khác định dạng là truy hồi sai)."""
    make_case(tmp_path)
    monkeypatch.setitem(btc.TRAIN_DATASETS, "re2-ob", "Online Boutique (test)")
    card = btc.build_card(CASE_ID, {"case_id": CASE_ID, "dataset": "re2-ob", "service": "cartservice", "fault": "cpu"},
                          tmp_path / "blind")
    ds = ReplayDataSource.load(tmp_path / "blind" / "re2-ob" / "cases" / CASE_ID)
    ctx = make_ctx(ds)
    assert rag.incident_time(ctx) == ds.alert_time
    query = rag.signature_query(rag.incident_deviations(ctx), "cartservice")
    assert query == card_embed_text(card["content"])
    assert "Root cause" not in query and "Loại lỗi" not in query


def test_runbook_query_has_no_service_names():
    ctx = make_ctx()
    devs = rag.incident_deviations(ctx)
    q = rag.runbook_query(devs, [s.service for s in ctx.top5][:3], ["HighLatency"])
    assert q.startswith("Triệu chứng:") and "Alert HighLatency" in q
    assert not any(s.service in q for s in ctx.top5)


# ---------------- tool search_knowledge ----------------
async def test_search_knowledge_records_hits_and_cost():
    store = FakeStore()
    ctx = make_ctx(knowledge=store)
    res = await rag.search_knowledge(ctx, "memory tăng", k=99, sources=["runbook"])
    assert [h.id for h in res.hits] == [RUNBOOK.id]
    assert store.calls == [("memory tăng", rag.MAX_K, ["runbook"])]  # k bị kẹp
    assert ctx.retrievals.ids == {RUNBOOK.id}
    assert ctx.retrievals.cost_usd == pytest.approx(0.000001)
    assert ctx.retrievals.searches[0]["hits"] == [RUNBOOK.id]


async def test_search_knowledge_disabled_unknown_source_and_errors():
    ctx = make_ctx(config=DiagnoseConfig(model="gpt-6-luna", use_rag=False), knowledge=FakeStore())
    with pytest.raises(rag.RagDisabledError):
        await rag.search_knowledge(ctx, "q")
    ctx = make_ctx(knowledge=FakeStore())
    with pytest.raises(ValueError, match="không hợp lệ"):
        await rag.search_knowledge(ctx, "q", sources=["dev_cases"])
    # Không có kho: kết quả rỗng, không lỗi.
    assert (await rag.search_knowledge(make_ctx(), "q")).hits == []
    # Kho lỗi: kết quả rỗng, lỗi ghi vào sổ, không raise.
    ctx = make_ctx(knowledge=FakeStore(fail=True))
    assert (await rag.search_knowledge(ctx, "q")).hits == []
    assert ctx.retrievals.errors and "ConnectionError" in ctx.retrievals.errors[0]


# ---------------- tra tự động cho prompt (single) ----------------
async def test_retrieve_for_prompt_searches_each_source_separately():
    store = FakeStore()
    ctx = make_ctx(knowledge=store)
    pk = await rag.retrieve_for_prompt(ctx, k_train=3, k_runbook=2)
    train_calls = [c for c in store.calls if c[2] == ["train_incident"]]
    rb_calls = [c for c in store.calls if c[2] == ["runbook"]]
    assert len(train_calls) == len(pk.train) >= 1 and all(c[1] == 3 for c in train_calls)
    assert len(rb_calls) == 1 and rb_calls[0][1] == 2
    assert all(c[0].startswith("## Dấu hiệu ở service gốc") for c in train_calls)  # cùng định dạng thẻ
    assert "[re1-ob-0001]" in pk.text and f"[{RUNBOOK.id}]" in pk.text
    assert "mem ×2, cpu ×1" in pk.text  # tóm tắt loại lỗi của các thẻ gần nhất
    assert "Root cause" not in pk.text  # mục Kết luận của thẻ không vào prompt (chỉ dấu hiệu + metadata)


async def test_retrieve_for_prompt_disabled_or_unavailable():
    off = make_ctx(config=DiagnoseConfig(model="gpt-6-luna", use_rag=False), knowledge=FakeStore())
    assert (await rag.retrieve_for_prompt(off)).text == rag.DISABLED_TEXT
    assert (await rag.retrieve_for_prompt(make_ctx())).text == rag.UNAVAILABLE_TEXT
    broken = make_ctx(knowledge=FakeStore(fail=True))
    assert (await rag.retrieve_for_prompt(broken)).text == rag.UNAVAILABLE_TEXT


# ---------------- Verifier ----------------
def test_check_citations_keeps_only_retrieved():
    kept, dropped = check_citations(["a", "x", "a", " ", "b"], {"a", "b"})
    assert kept == ["a", "b"] and dropped == ["x"]
    assert check_citations(["a"], None) == ([], ["a"])


def test_check_grounding_reports_citations():
    ds = FakeDataSource()
    graph = build_service_graph(ds.topology(ds.window()))
    run = RunResult(references=["rb-1", "made-up"])
    report = check_grounding(run, EvidenceLedger(), graph, retrieved={"rb-1"})
    assert report.cited_refs == ["rb-1"] and report.dropped_refs == ["made-up"]


def test_parse_run_keeps_references_as_strings():
    run = parse_run(json.dumps({"ranking": [], "root_cause": None, "references": ["rb-1", 3, "rb-1", "re1-ob-0001"]}))
    assert run.references == ["rb-1", "re1-ob-0001"]


# ---------------- diagnose end-to-end ----------------
async def test_diagnose_citations_only_from_this_run_and_cost_counted():
    store = FakeStore()
    llm = ScriptedLLM(lambda m: good_answer(m, references=[RUNBOOK.id, "re1-ob-0001", "rb-99-invented#x"]))
    rca = await run_diag(llm, knowledge=store)

    user = llm.calls[0][1]["content"]
    assert "## Tri thức tham khảo" in user and f"[{RUNBOOK.id}]" in user
    assert rca.root_cause == ROOT_CAUSE
    assert [c.ref for c in rca.citations] == [RUNBOOK.id, "re1-ob-0001"]
    assert rca.references == [RUNBOOK.id, "re1-ob-0001"]
    rb = rca.citations[0]
    assert rb.source == "runbook" and rb.location.endswith("rb-02-memory-oom.md") and rb.excerpt and rb.score == 0.61
    assert "rb-99-invented#x" in rca.summary  # Verifier báo đã bỏ
    assert rca.cost_usd == pytest.approx(0.01 + 0.000001 * len(store.calls))


async def test_diagnose_without_rag_has_no_citations_and_no_store_calls():
    store = FakeStore()
    llm = ScriptedLLM(lambda m: good_answer(m, references=[RUNBOOK.id]))
    rca = await run_diag(llm, config=DiagnoseConfig(model="gpt-6-luna", use_rag=False), knowledge=store)
    assert store.calls == []
    assert rag.DISABLED_TEXT in llm.calls[0][1]["content"]
    assert rca.citations == [] and rca.references == []
    assert rca.root_cause == ROOT_CAUSE  # citation bị bỏ không ảnh hưởng kết luận
    assert rca.cost_usd == pytest.approx(0.01)


async def test_diagnose_store_down_still_concludes():
    llm = ScriptedLLM(good_answer)
    rca = await run_diag(llm, knowledge=FakeStore(fail=True))
    assert rca.root_cause == ROOT_CAUSE and rca.citations == []
    assert rag.UNAVAILABLE_TEXT in llm.calls[0][1]["content"]
