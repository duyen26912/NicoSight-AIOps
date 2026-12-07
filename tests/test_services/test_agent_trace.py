"""G5-30: sổ quá trình chẩn đoán (`src/services/agent_trace.py`).

- Kết quả RCA và các lời gọi LLM giống hệt khi bật / tắt ghi sổ (Dev regression không đổi).
- Đủ các tầng (evidence → RAG → vòng ReAct / LLM / tool → checklist → Verifier), cây đúng, có cả khi tắt Langfuse.
- Ngoài `run_scope` là no-op; sổ lỗi không làm hỏng chẩn đoán; redact + cắt ngắn; không lưu messages gửi LLM.
- Bước đang chạy được ghép khi đọc; pipeline live ghi đúng generation; sự kiện `diagnosis.step` được phát.
"""

from __future__ import annotations

import asyncio
import threading

import pytest

from src.agents.diagnose import diagnose
from src.agents.react_investigator import make_react_investigator
from src.services import agent_trace, events, tracing
from src.services.agent_trace import MemoryStepLedger, StepRecord, compact, run_scope, stage_of, use_ledger
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource
from tests.test_agents.test_investigator import ScriptedLLM
from tests.test_agents.test_react_investigator import REACT, all_ids, final, tools
from tests.test_services.test_diagnosis_pipeline import RESTART, Env, confident

VOLATILE = {"started_at", "finished_at", "elapsed_s"}


def scenario() -> ScriptedLLM:
    """Gọi 2 tool rồi kết luận; lần kết luận đầu thiếu ruled_out → checklist phản hồi, lần sau đạt."""
    return ScriptedLLM(
        tools(("get_error_logs", {"service": ROOT_CAUSE}), ("get_traces", {"service": ROOT_CAUSE})),
        lambda m: final(m, ruled_out=[]),
        lambda m: final(m, evidence_ids=all_ids(m, ROOT_CAUSE)),
    )


async def run_once(*, record: bool, ledger=None):
    llm = scenario()
    inv = make_react_investigator(llm)

    async def go():
        return await diagnose(FakeDataSource(), incident_id="inc-t", mode="replay", config=REACT, investigator=inv)

    if not record:
        return await go(), llm
    with use_ledger(ledger), run_scope("inc-t", 1):
        res = await go()
    return res, llm


@pytest.fixture
def ledger():
    return MemoryStepLedger()


# ---------------- không đổi hành vi ----------------
async def test_rca_identical_with_and_without_recorder(ledger):
    plain, llm_plain = await run_once(record=False)
    traced, llm_traced = await run_once(record=True, ledger=ledger)
    assert plain.model_dump(exclude=VOLATILE) == traced.model_dump(exclude=VOLATILE)
    assert llm_plain.calls == llm_traced.calls  # cùng prompt, cùng lượt
    assert ledger.steps("inc-t"), "có ghi sổ"


async def test_outside_scope_is_noop(ledger):
    with use_ledger(ledger):
        await run_once(record=False)
        agent_trace.flush()
    assert ledger.steps("inc-t") == []
    assert not agent_trace.active()

    async def chat(messages):
        return None

    assert tracing.traced_chat(chat) is chat  # tắt Langfuse, ngoài scope: không bọc


# ---------------- nội dung sổ ----------------
async def test_steps_cover_every_layer_as_a_tree(ledger):
    await run_once(record=True, ledger=ledger)
    trace = agent_trace.get_trace("inc-t", ledger=ledger)
    steps = trace.steps
    names = [s.name for s in steps]
    assert trace.status == "done" and trace.generation == 1 and trace.generations == [1]
    for expected in ("diagnose", "topology", "ranking", "investigate", "collect", "rag", "iteration-1", "llm",
                     "tool:get_error_logs", "tool:get_traces", "checklist", "grounding"):
        assert expected in names, expected
    assert [s.seq for s in steps] == list(range(1, len(steps) + 1))
    by_seq = {s.seq: s for s in steps}
    root = steps[0]
    assert root.name == "diagnose" and root.parent_seq is None and root.stage == "pipeline"
    assert all(s.parent_seq in by_seq for s in steps[1:]), "mọi bước con có cha trong sổ"
    assert all(s.status in ("ok", "warning") and s.ended_at and s.duration_ms is not None for s in steps)

    # Tool nằm trong vòng ReAct (iteration-N) → investigate; lời gọi LLM nằm trong iteration.
    tool = next(s for s in steps if s.name == "tool:get_error_logs")
    assert by_seq[tool.parent_seq].name == "investigate" and tool.stage == "investigate"
    assert tool.input == {"service": ROOT_CAUSE} and tool.output["ok"] is True and tool.metadata == {"round": 1}
    llm = [s for s in steps if s.kind == "generation"]
    assert len(llm) == 3 and all(by_seq[s.parent_seq].name.startswith("iteration-") for s in llm)
    assert llm[0].input == {"messages": 2}, "không lưu prompt gửi LLM"
    assert "tool_calls" in llm[0].output and llm[0].model == "fake"
    assert trace.llm_calls == 3 and trace.tokens == 3 * 1200 and trace.cost_usd == pytest.approx(0.03)
    assert trace.tool_calls == 2

    # Checklist: lần 1 thiếu (bị trả lại), lần 2 đạt và được nhận; có trạng thái có cấu trúc.
    checks = [s for s in steps if s.name == "checklist"]
    assert [c.output["accepted"] for c in checks] == [False, True]
    assert checks[0].status == "warning" and checks[0].output["items"]["unconsidered"]
    assert checks[1].status == "ok" and checks[1].output["missing"] == []
    items = checks[1].output["items"]
    assert items["sources_ok"] and items["path_valid"] and items["root_cause"] == ROOT_CAUSE

    ranking = next(s for s in steps if s.name == "ranking")
    assert ranking.stage == "evidence" and ranking.output[0]["per_method"]
    grounding = next(s for s in steps if s.name == "grounding")
    assert grounding.stage == "verify" and grounding.output["grounded_ids"]
    # G6-17: Verifier ghi nguồn được tính + kết quả luật; tool ghi phần đầu nội dung LLM đọc; header có budget
    assert grounding.output["sources"] and grounding.output["path_checked"] is True
    assert grounding.output["rule_reason"] is None
    assert isinstance(tool.output["content"], str) and tool.output["content"]
    assert trace.budget_usd == REACT.budget_usd and trace.embedding_cost_usd == 0.0


def test_stage_of():
    assert [stage_of(n) for n in ("incident", "ranking", "search_knowledge", "tool:x", "attempt-1", "grounding",
                                  "propose", "llm", "whatever")] == [
        "pipeline", "evidence", "rag", "investigate", "investigate", "verify", "propose", "investigate", "other"]


def test_compact_redacts_and_truncates():
    assert compact({"key": "sk-" + "a" * 30}) == {"key": "[REDACTED]"}
    assert compact("x" * 5000, limit=10) == "x" * 10 + "… (cắt, còn 4990 ký tự)"  # G6-17: cắt có báo
    big = compact({"rows": list(range(5000))}, limit=100)
    assert big["_truncated"] is True and len(big["preview"]) == 101
    assert compact({"at": object()})["at"].startswith("<object")  # không JSON được → chuỗi


def test_secret_in_tool_output_is_redacted(ledger):
    with use_ledger(ledger), run_scope("inc-s", 2):
        with tracing.observe("tool:x", as_type="tool", input={"q": "Bearer " + "t" * 40}) as sp:
            sp.update(output={"dsn": "postgresql://u:p@db/x"})
    step = ledger.steps("inc-s")[0]
    assert "t" * 40 not in str(step.input) and "p@db" not in str(step.output)


# ---------------- an toàn ----------------
class BrokenLedger:
    storage = "memory"

    def add(self, rec):
        raise RuntimeError("db down")

    def steps(self, incident_id):
        return []


async def test_ledger_error_does_not_break_diagnosis():
    before = agent_trace.unrecorded_steps()
    plain, _ = await run_once(record=False)
    broken, _ = await run_once(record=True, ledger=BrokenLedger())
    assert plain.model_dump(exclude=VOLATILE) == broken.model_dump(exclude=VOLATILE)
    assert agent_trace.unrecorded_steps() > before


def test_exception_marks_step_error_and_is_reraised(ledger):
    with use_ledger(ledger), run_scope("inc-e", 1):
        with pytest.raises(ValueError), tracing.observe("collect"):
            raise ValueError("boom")
    step = ledger.steps("inc-e")[0]
    assert step.status == "error" and step.status_message == "ValueError: boom"


def test_timeout_and_cancel_messages_have_context(ledger):
    """G6-17: exception rỗng (TimeoutError / CancelledError) vẫn cho biết bước nào, sau bao lâu, ngưỡng nào."""
    with use_ledger(ledger), run_scope("inc-to", 1):
        with pytest.raises(TimeoutError), tracing.observe("investigate", metadata={"timeout_s": 150.0}):
            raise TimeoutError()
        with pytest.raises(asyncio.CancelledError), tracing.observe("tool:get_traces"):
            raise asyncio.CancelledError()
    agent_trace.flush()
    inv, tool = ledger.steps("inc-to")
    assert inv.status == "error" and inv.status_message.startswith("Quá thời gian ở bước investigate sau ")
    assert "timeout_s = 150 s" in inv.status_message
    assert tool.status_message.startswith("Bị huỷ ở bước tool:get_traces sau ")


def test_trace_sums_embedding_cost_and_reads_budget(ledger):
    with use_ledger(ledger), run_scope("inc-c", 1):
        for cost in (0.000002, 0.000003):
            with tracing.observe("search_knowledge", as_type="retriever") as sp:
                sp.update(output={"hits": [], "cost_usd": cost})
        with tracing.observe("grounding", as_type="guardrail") as sp:
            sp.update(output={"budget_usd": 1.0, "cost_usd": 0.01})
    agent_trace.flush()
    trace = agent_trace.get_trace("inc-c", ledger=ledger)
    assert trace.embedding_cost_usd == pytest.approx(0.000005) and trace.budget_usd == 1.0


# ---------------- đọc khi đang chạy ----------------
def test_running_steps_are_merged_while_diagnosing(ledger):
    inside, release = threading.Event(), threading.Event()

    def worker():
        with use_ledger(ledger), run_scope("inc-run", 3), tracing.observe("incident", as_type="chain"):
            with tracing.observe("topology"):
                pass
            with tracing.observe("investigate", as_type="chain"):
                inside.set()
                release.wait(5)

    t = threading.Thread(target=worker)
    t.start()
    assert inside.wait(5)
    agent_trace.flush()
    live = agent_trace.get_trace("inc-run", ledger=ledger)
    release.set()
    t.join(5)
    assert live.status == "running" and live.generation == 3 and live.finished_at is None
    assert {s.name: s.status for s in live.steps} == {"incident": "running", "topology": "ok", "investigate": "running"}

    done = agent_trace.get_trace("inc-run", ledger=ledger)
    assert done.status == "done" and all(s.status == "ok" for s in done.steps) and done.duration_ms is not None


def test_empty_and_older_generation(ledger):
    assert agent_trace.get_trace("nope", ledger=ledger).status == "empty"
    for gen in (1, 2):
        with use_ledger(ledger), run_scope("inc-g", gen), tracing.observe(f"step-{gen}"):
            pass
    latest = agent_trace.get_trace("inc-g", ledger=ledger, trace_url="https://lf/x")
    old = agent_trace.get_trace("inc-g", 1, ledger=ledger, trace_url="https://lf/x")
    assert latest.generations == [1, 2] and latest.steps[0].name == "step-2" and latest.trace_url == "https://lf/x"
    assert old.generation == 1 and old.steps[0].name == "step-1" and old.trace_url is None


# ---------------- pipeline live + sự kiện ----------------
def test_pipeline_records_generation_and_publishes_events(ledger, monkeypatch):
    published: list[dict] = []
    orig = events.publish

    def spy(kind, incident_id=None, **kw):
        if kind == "diagnosis.step":
            published.append({"incident_id": incident_id, **kw.get("extra", {})})
        return orig(kind, incident_id, **kw)

    monkeypatch.setattr(events, "publish", spy)

    def result(incident_id):
        with tracing.observe("ranking"):
            pass
        return confident(incident_id, RESTART)

    with use_ledger(ledger):
        env = Env(result)
        inc = env.open()
        assert env.pipeline.on_incident_created(inc).outcome == "started"
        trace = agent_trace.get_trace(inc, ledger=ledger)
    assert trace.status == "done" and trace.generation == 1
    assert [s.name for s in trace.steps] == ["incident", "ranking", "propose"]
    assert [s.stage for s in trace.steps] == ["pipeline", "evidence", "propose"]
    assert trace.steps[0].output["outcome"] == "awaiting_approval" and trace.steps[2].output["outcome"] == "created"
    statuses = [(e["name"], e["status"]) for e in published if e["incident_id"] == inc]
    assert ("ranking", "running") in statuses and ("ranking", "ok") in statuses
    assert all(e["generation"] == 1 for e in published)


def test_record_roundtrip_to_step():
    rec = StepRecord(incident_id="i", generation=1, seq=1, parent_seq=None, name="llm", kind="generation",
                     started_at=agent_trace.datetime.now(agent_trace.UTC))
    assert rec.to_step().status == "running" and rec.to_step().duration_ms is None


def test_concurrent_tasks_keep_their_parent(ledger):
    async def main():
        async def child(n):
            with tracing.observe(f"tool:{n}", as_type="tool"):
                await asyncio.sleep(0.01)

        with tracing.observe("investigate", as_type="chain"):
            await asyncio.gather(child("a"), child("b"))

    with use_ledger(ledger), run_scope("inc-c", 1):
        asyncio.run(main())
    steps = {s.name: s for s in ledger.steps("inc-c")}
    assert steps["tool:a"].parent_seq == steps["tool:b"].parent_seq == steps["investigate"].seq
