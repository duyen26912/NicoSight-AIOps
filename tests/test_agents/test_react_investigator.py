"""G4-02.3: vòng ReAct có giới hạn với LLM giả có kịch bản.

Kịch bản theo ticket: kết luận ngay; gọi 3 tool rồi kết luận; lặp mãi → dừng ở max_iterations; vượt ngân sách → dừng;
timeout → dừng; JSON sai → sửa; checklist chưa đạt → trả danh sách thiếu; max_iterations=0 ≡ bản 1 lần gọi;
giao thức native; investigator="single" giữ nguyên hành vi. LLM độc hại nằm ở tests/safety (S47).
"""

from __future__ import annotations

import json
import re

import pytest

from src.agents import diagnose as diagnose_mod
from src.agents.diagnose import DiagnoseConfig, diagnose
from src.agents.investigator import make_llm_investigator
from src.agents.llm_client import LLMReply, ToolCall
from src.agents.react_investigator import checklist, interpret, make_react_investigator
from src.models.rca import RunResult
from tests.fixtures.fake_datasource import EXPECTED_PATH, ROOT_CAUSE, FakeDataSource
from tests.test_agents.test_investigator import ScriptedLLM

REACT = DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=4)
_ID_LINE = re.compile(r"^\[(?P<id>[mltg]-\d+)\] \((?P<src>\w+), (?P<svc>[^)]+)\) ", re.M)


def all_ids(messages, service: str, sources=("metrics", "logs", "traces")) -> list[str]:
    """ID LLM đã thấy (prompt đầu + mọi kết quả tool) của `service` theo nguồn."""
    text = "\n".join(str(m.get("content") or "") for m in messages if m["role"] in ("user", "tool"))
    return list(dict.fromkeys(m["id"] for m in _ID_LINE.finditer(text) if m["svc"] == service and m["src"] in sources))


def final(messages, **override) -> str:
    body = {
        "ranking": [ROOT_CAUSE, "checkoutservice", "frontend"],
        "root_cause": ROOT_CAUSE,
        "fault_type": "mem",
        "propagation_path": EXPECTED_PATH,
        "evidence_ids": all_ids(messages, ROOT_CAUSE),
        "ruled_out": [{"service": "productcatalogservice", "reason": "latency bình thường", "evidence_ids": []},
                      {"service": "currencyservice", "reason": "không có lỗi", "evidence_ids": []}],
        "summary": "paymentservice hết bộ nhớ, checkout và frontend lỗi theo.",
        "recommendation": {"action": "rollout_restart", "target": ROOT_CAUSE, "replicas": None, "rationale": "x"},
    }
    return json.dumps(body | override)


def tools(*calls) -> callable:
    return lambda m: json.dumps({"tool_calls": [{"name": n, "args": a} for n, a in calls], "thought": "đào sâu"})


def forced_then_final(m) -> str:
    """Gọi tool cho tới khi hệ thống ép kết luận."""
    last = m[-1]["content"] or ""
    if "Dừng điều tra" in last:
        return final(m)
    return tools(("get_error_logs", {"service": ROOT_CAUSE}))(m)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


async def run(llm, config=REACT, **kw):
    ds = FakeDataSource()
    inv = make_react_investigator(llm, **kw)
    res = await diagnose(ds, incident_id="inc-r", mode="replay", config=config, investigator=inv)
    return res, ds


# ---------------- kịch bản ----------------
async def test_concludes_immediately_without_tools():
    llm = ScriptedLLM(final)
    res, ds = await run(llm)
    assert res.confidence == "medium" and res.root_cause == ROOT_CAUSE
    assert res.runs[0].iterations == 1 and len(llm.calls) == 1
    system = llm.calls[0][0]["content"]
    assert "get_golden_signals" in system and "{{" not in system and "tool_calls" in system


async def test_three_tools_then_conclusion():
    llm = ScriptedLLM(
        tools(("get_error_logs", {"service": ROOT_CAUSE}), ("get_traces", {"service": ROOT_CAUSE}),
              ("get_neighbors", {"service": "checkoutservice"})),
        lambda m: final(m, evidence_ids=all_ids(m, ROOT_CAUSE) + all_ids(m, "checkoutservice", ("topology",))),
    )
    res, ds = await run(llm)
    assert res.confidence == "medium" and res.runs[0].iterations == 2
    assert res.cost_usd == pytest.approx(0.02) and res.runs[0].tokens == 2400
    results = llm.calls[1][-1]["content"]
    assert results.startswith("KẾT QUẢ TOOL") and "### get_neighbors" in results and "[g-1]" in results
    assert {c[0] for c in ds.calls} <= {"metrics", "topology", "logs", "traces"}


async def test_endless_tool_calls_stop_at_max_iterations_then_conclude():
    llm = ScriptedLLM(*[forced_then_final] * 10)
    res, _ = await run(llm, config=DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=3))
    assert res.confidence == "medium" and len(llm.calls) == 4  # 3 vòng tool + 1 vòng ép kết luận
    assert "max_iterations" in llm.calls[3][-1]["content"]


async def test_stubborn_llm_after_forced_stop_ends_uncertain_with_cost():
    llm = ScriptedLLM(*[tools(("get_traces", {"service": ROOT_CAUSE}))] * 10)
    res, _ = await run(llm, config=DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=2))
    assert res.uncertain_reason == "error" and "vẫn đòi gọi tool" in res.summary
    assert len(llm.calls) == 4 and res.cost_usd == pytest.approx(0.04)  # 2 vòng + ép + 1 lần sửa


async def test_budget_stops_exploration_before_cap():
    llm = ScriptedLLM(*[forced_then_final] * 10, cost=0.3)
    res, _ = await run(llm, config=DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=10,
                                                  budget_usd=1.0))
    assert "budget" in llm.calls[-1][-1]["content"] and len(llm.calls) == 3
    assert res.cost_usd == pytest.approx(0.9) and res.confidence == "medium"  # không vượt hard cap


async def test_soft_timeout_forces_conclusion():
    clock = Clock()
    llm = ScriptedLLM(*[forced_then_final] * 10)
    orig = llm.__call__

    async def ticking(messages):
        clock.t += 40.0
        return await orig(messages)

    llm.__call__ = ticking  # type: ignore[method-assign]
    inv = make_react_investigator(lambda m: ticking(m), clock=clock)
    cfg = DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=10, timeout_s=150)
    res = await diagnose(FakeDataSource(), incident_id="inc-r", mode="replay", config=cfg, investigator=inv)
    assert res.confidence == "medium"
    assert len(llm.calls) == 4 and "timeout" in llm.calls[3][-1]["content"]  # 120s ≥ 0.7 × 150s


async def test_invalid_json_is_repaired_once():
    llm = ScriptedLLM(lambda m: "không phải json", final)
    res, _ = await run(llm)
    assert res.confidence == "medium" and res.runs[0].iterations == 2
    assert "JSON không hợp lệ" in llm.calls[1][-1]["content"]


async def test_invalid_json_twice_is_error():
    res, _ = await run(ScriptedLLM(lambda m: "???", lambda m: "!!!"))
    assert res.uncertain_reason == "error" and res.cost_usd == pytest.approx(0.02)


async def test_checklist_feedback_lists_what_is_missing():
    llm = ScriptedLLM(lambda m: final(m, ruled_out=[]), final)
    res, _ = await run(llm)
    feedback = llm.calls[1][-1]["content"]
    assert feedback.startswith("Checklist chưa đạt") and "currencyservice" in feedback
    assert "productcatalogservice" in feedback and res.confidence == "medium"


async def test_checklist_not_met_is_accepted_after_limited_feedback():
    one_source = lambda m: final(m, evidence_ids=all_ids(m, ROOT_CAUSE, ("metrics",)))  # noqa: E731
    llm = ScriptedLLM(one_source, one_source, one_source)
    res, _ = await run(llm, checklist_rounds=2)
    assert len(llm.calls) == 3 and res.uncertain_reason == "insufficient_sources"  # diagnose quyết, như bản 1 lần


async def test_max_iterations_zero_is_the_single_investigator():
    cfg0 = DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=0)
    a = ScriptedLLM(final)
    b = ScriptedLLM(final)
    r_react = await diagnose(FakeDataSource(), incident_id="i", mode="replay", config=cfg0,
                             investigator=make_react_investigator(a))
    r_single = await diagnose(FakeDataSource(), incident_id="i", mode="replay", config=cfg0,
                              investigator=make_llm_investigator(b))
    assert a.calls == b.calls  # cùng prompt (rca_mvp.md), cùng 1 lời gọi
    assert r_react.runs == r_single.runs and r_react.root_cause == r_single.root_cause


async def test_runbook_references_are_counted_by_code(monkeypatch):
    """ID tool trả luôn vào references (code đếm); ID LLM trích được giữ như bản single, nhưng Verifier chỉ để lại
    ID có trong sổ tra cứu `ctx.retrievals` → ID bịa không tới kết quả cuối."""
    from src.agents.tools import observability as obs

    monkeypatch.setattr(obs, "RUNBOOK_SEARCH", lambda q, k: [obs.RunbookHit("rb:memory#0", "OOM", "tăng limit")])
    llm = ScriptedLLM(tools(("search_knowledge", {"query": "OOMKilled memory"})),
                      lambda m: final(m, references=["rb:bịa#9"]))
    res, _ = await run(llm)
    assert "[rb:memory#0]" in llm.calls[1][-1]["content"]
    assert set(res.runs[0].references) == {"rb:bịa#9", "rb:memory#0"}
    assert res.references == ["rb:memory#0"]
    assert [c.ref for c in res.citations] == ["rb:memory#0"]


async def test_first_turn_gets_same_rag_knowledge_as_single(monkeypatch):
    """Lượt 0 của react = đầu vào của bản single, gồm cả khối tri thức RAG; ID LLM trích từ khối đó qua Verifier."""
    import src.agents.react_investigator as react_mod
    from src.agents.tools.rag import PromptKnowledge
    from src.services.vector_store import KnowledgeHit, SearchResult

    hit = KnowledgeHit(id="re2-ss-0001", kind="train_incident", source="train", title="thẻ", content="mem", score=0.9)

    async def fake_retrieve(ctx, **kw):
        ctx.retrievals.record("q", 3, None, SearchResult([hit], "vector"))
        return PromptKnowledge("### Sự cố tương tự trong tập Train\n- [re2-ss-0001] loại lỗi mem")

    monkeypatch.setattr(react_mod, "retrieve_for_prompt", fake_retrieve)
    llm = ScriptedLLM(lambda m: final(m, references=["re2-ss-0001"]))
    res, _ = await run(llm)
    assert "[re2-ss-0001]" in llm.calls[0][1]["content"]
    assert res.references == ["re2-ss-0001"] and [c.ref for c in res.citations] == ["re2-ss-0001"]


class SyncStore:
    """KnowledgeStore giả, bản đồng bộ (tool chạy trong thread gọi `store.search`): lọc theo nguồn, ghi lời tra."""

    def __init__(self, hits, fail=False):
        self.hits, self.fail, self.calls = hits, fail, []

    def search(self, query, k=5, sources=None):
        from src.services.vector_store import SearchResult

        self.calls.append((query, k, list(sources) if sources is not None else None))
        if self.fail:
            raise RuntimeError("db down")
        return SearchResult([h for h in self.hits if sources is None or h.kind in sources][:k], "vector",
                            "text-embedding-3-small", input_tokens=20, cost_usd=0.000002)

    async def asearch(self, query, k=5, sources=None):  # lượt 0 (retrieve_for_prompt) dùng bản async
        return self.search(query, k, sources)


def _hits():
    from src.services.vector_store import KnowledgeHit

    return [KnowledgeHit(id="rb-02#a", kind="runbook", source="rb-02.md", title="OOM", content="tăng limit", score=0.8),
            KnowledgeHit(id="re1-ob-0007", kind="train_incident", source="rcaeval:re1-ob/re1-ob-0007",
                         title="re1-ob-0007: mem tại y", content="memory tăng rất mạnh", score=0.9)]


def test_search_knowledge_tool_calls_g408_core_with_source_filter():
    """Tool ReAct đi qua đúng `rag.search_knowledge_sync` (G4-08): lọc nguồn, ghi sổ tra cứu + chi phí embedding."""
    from types import SimpleNamespace

    from src.agents.tools import observability as obs
    from src.agents.tools.rag import RetrievalLog

    store = SyncStore(_hits())
    ctx = SimpleNamespace(config=DiagnoseConfig(model="mock-llm"), knowledge=store, retrievals=RetrievalLog(),
                          ledger=None)
    res = obs.run_tool(ctx, "search_knowledge", {"query": "memory tăng mạnh", "source": "train_incident", "k": 2})
    assert res.ok and res.references == ["re1-ob-0007"] and "(train_incident)" in res.content
    assert store.calls == [("memory tăng mạnh", 2, ["train_incident"])]
    assert ctx.retrievals.ids == {"re1-ob-0007"} and ctx.retrievals.cost_usd > 0
    assert ctx.retrievals.searches[0]["sources"] == ["train_incident"]
    assert not res.evidence_ids  # tri thức tham khảo không phải evidence của sự cố

    both = obs.run_tool(ctx, "search_knowledge", {"query": "OOMKilled"})
    assert set(both.references) == {"rb-02#a", "re1-ob-0007"} and store.calls[-1][2] is None

    bad = obs.run_tool(ctx, "search_knowledge", {"query": "x", "source": "dev_case"})
    assert not bad.ok and bad.error == "bad_args" and "train_incident" in bad.content
    assert len(store.calls) == 2  # tham số sai không chạm kho


def test_search_knowledge_tool_store_error_and_no_store():
    from types import SimpleNamespace

    from src.agents.tools import observability as obs
    from src.agents.tools.rag import RetrievalLog

    ctx = SimpleNamespace(config=DiagnoseConfig(model="mock-llm"), knowledge=SyncStore([], fail=True),
                          retrievals=RetrievalLog(), ledger=None)
    res = obs.run_tool(ctx, "search_knowledge", {"query": "x"})
    assert res.ok and "lỗi" in res.content and not res.references and ctx.retrievals.errors

    ctx.knowledge = None  # máy dev / test không có pgvector: thẻ Train không tra được, runbook theo từ khoá
    res = obs.run_tool(ctx, "search_knowledge", {"query": "x", "source": "train_incident"})
    assert res.ok and "chưa sẵn sàng" in res.content and not res.references


def test_search_knowledge_schema_has_source_enum():
    from src.agents.tools import observability as obs
    from src.agents.tools.rag import KNOWLEDGE_SOURCES

    spec = next(t["function"] for t in obs.openai_tools() if t["function"]["name"] == "search_knowledge")
    assert spec["parameters"]["properties"]["source"]["enum"] == list(KNOWLEDGE_SOURCES)
    assert spec["parameters"]["required"] == ["query"]
    assert "source?: runbook|train_incident|rejection" in obs.render_tool_catalog()
    assert "search_runbook" not in obs.TOOLS  # một tên RAG duy nhất, trùng hàm G4-08


async def test_react_loop_cites_train_incident_found_by_search_knowledge():
    """LLM tra thẻ Train bằng `search_knowledge` → ID vào references (code đếm) → qua Verifier → citation."""
    store = SyncStore(_hits())
    llm = ScriptedLLM(tools(("search_knowledge", {"query": "memory tăng rất mạnh", "source": "train_incident"})),
                      final)
    res = await diagnose(FakeDataSource(), incident_id="inc-k", mode="replay", config=REACT,
                         investigator=make_react_investigator(llm), knowledge=store)
    assert "[re1-ob-0007]" in llm.calls[1][-1]["content"]
    assert res.references == ["re1-ob-0007"] and [c.ref for c in res.citations] == ["re1-ob-0007"]
    assert store.calls[-1][2] == ["train_incident"]


async def test_tool_trace_is_counted_by_code():
    ds = FakeDataSource()
    llm = ScriptedLLM(tools(("get_traces", {"service": ROOT_CAUSE}), ("get_weather", {})), final)
    seen = {}
    inner = make_react_investigator(llm)

    async def spy(ctx):
        try:
            return await inner(ctx)
        finally:
            seen["trace"] = list(ctx.tool_trace)

    await diagnose(ds, incident_id="i", mode="replay", config=REACT, investigator=spy)
    assert [(t["tool"], t["ok"], t["error"]) for t in seen["trace"]] == [
        ("get_traces", True, None), ("get_weather", False, "unknown_tool")]
    assert all(t["round"] == 1 for t in seen["trace"])


async def test_too_many_calls_per_round_are_skipped():
    calls = [("get_traces", {"service": ROOT_CAUSE})] * 3
    llm = ScriptedLLM(tools(*calls), final)
    await run(llm, max_calls_per_round=2)
    assert "tối đa 2 tool mỗi lượt" in llm.calls[1][-1]["content"]


# ---------------- giao thức native ----------------
class NativeLLM:
    """LLM giả kiểu tool calling: lượt 1 gọi 2 tool qua `tool_calls`, lượt sau kết luận."""

    def __init__(self, cost=0.01):
        self.calls: list[list[dict]] = []
        self.cost = cost

    async def __call__(self, messages):
        self.calls.append([dict(m) for m in messages])
        if len(self.calls) == 1:
            return LLMReply(content="", cost_usd=self.cost, tool_calls=(
                ToolCall("call_1", "get_error_logs", {"service": ROOT_CAUSE}, '{"service": "paymentservice"}'),
                ToolCall("call_2", "rollout_restart", {"target": ROOT_CAUSE}, '{"target": "paymentservice"}'),
            ))
        return LLMReply(content=final(messages), cost_usd=self.cost)


async def test_native_protocol_uses_tool_messages():
    llm = NativeLLM()
    res, ds = await run(llm, protocol="native")
    assert res.confidence == "medium"
    second = llm.calls[1]
    assistant = second[2]
    assert assistant["role"] == "assistant" and [c["id"] for c in assistant["tool_calls"]] == ["call_1", "call_2"]
    tool_msgs = [m for m in second if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["call_1", "call_2"]
    assert "TỪ CHỐI" in tool_msgs[1]["content"] and "OOMKilled" in tool_msgs[0]["content"]


async def test_native_forced_conclusion_uses_final_chat():
    tool_llm = ScriptedLLM()  # không được gọi tới lượt ép kết luận

    async def always_tools(messages):
        tool_llm.calls.append(messages)
        return LLMReply(content="", cost_usd=0.01,
                        tool_calls=(ToolCall(f"c{len(tool_llm.calls)}", "get_traces", {"service": ROOT_CAUSE}, "{}"),))

    final_llm = ScriptedLLM(final)
    cfg = DiagnoseConfig(model="gpt-6-luna", investigator="react", max_iterations=2)
    res = await diagnose(FakeDataSource(), incident_id="i", mode="replay", config=cfg,
                         investigator=make_react_investigator(always_tools, protocol="native", final_chat=final_llm))
    assert len(tool_llm.calls) == 2 and len(final_llm.calls) == 1 and res.confidence == "medium"


def test_interpret_json_protocol_variants():
    r = lambda c: LLMReply(content=c)  # noqa: E731
    p = interpret(r('{"tool_calls": [{"name": "get_traces", "args": {"service": "a"}}, "rác"]}'), "json")
    assert [c.name for c in p.calls] == ["get_traces", ""] and p.calls[1].arguments is None
    p = interpret(r('{"tool_calls": [], "thought": "xong", "root_cause": null}'), "json")
    assert not p.calls and json.loads(p.final_text) == {"root_cause": None}
    p = interpret(r("```json\n{\"root_cause\": null}\n```"), "json")
    assert not p.calls and p.final_text.startswith("```")


def test_checklist_rules():
    from tests.test_agents.test_observability_tools import make_ctx

    ctx = make_ctx()
    assert "chưa có root_cause" in checklist(ctx, RunResult())[0]
    run_ = RunResult(root_cause=ROOT_CAUSE, ranking=[ROOT_CAUSE], propagation_path=[ROOT_CAUSE, "productcatalogservice"],
                     evidence_ids=["m-99"])
    missing = " | ".join(checklist(ctx, run_))
    assert "≥ 2 nguồn" in missing and "m-99" in missing and "productcatalogservice→paymentservice" in missing
    assert "checkoutservice" in missing  # chưa xét


# ---------------- chọn investigator bằng config ----------------
def test_default_config_is_react_and_dispatches_by_config(monkeypatch):
    """Quyết định G4-02 (27/11, JOURNAL): mặc định react, giao thức json; single vẫn chọn được (đường lùi)."""
    from src.config import Settings

    assert DiagnoseConfig().investigator == "react" and DiagnoseConfig().tool_protocol == "json"
    assert Settings.model_fields["diagnose_investigator"].default == "react"
    made = []
    import src.agents.llm_client as llm_client

    monkeypatch.setattr(llm_client, "openai_chat", lambda *a, **kw: made.append(kw) or ScriptedLLM())
    assert diagnose_mod.default_investigator(DiagnoseConfig()).__qualname__.startswith("make_react_investigator")
    single = diagnose_mod.default_investigator(DiagnoseConfig(investigator="single"))
    assert single.__qualname__.startswith("make_llm_investigator")
    made.clear()
    diagnose_mod.default_investigator(DiagnoseConfig(investigator="react", tool_protocol="native"))
    assert made[0]["tools"] and made[1]["tool_choice"] == "none"


def test_from_settings_reads_investigator(monkeypatch):
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "diagnose_investigator", "react")
    assert DiagnoseConfig.from_settings().investigator == "react"
    assert DiagnoseConfig.from_settings(investigator="single").investigator == "single"
