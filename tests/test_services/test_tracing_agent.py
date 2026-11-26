"""G3-14: trace Langfuse cho mỗi lần chẩn đoán (bước, token, chi phí theo incident).

Dùng SDK Langfuse thật nhưng span xuất vào bộ nhớ (`InMemorySpanExporter`): kiểm đúng attribute sẽ gửi lên
Langfuse Cloud mà không cần mạng hay key thật. Thiếu key → no-op.
"""

from __future__ import annotations

import asyncio
import json
import threading
import uuid

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src.agents.diagnose import DiagnoseConfig, diagnose
from src.agents.investigator import make_llm_investigator
from src.agents.llm_client import LLMReply
from src.config import Settings
from src.models.incident import Alert
from src.services import tracing
from src.services.diagnosis_pipeline import DiagnosisPipeline, run_diagnose
from tests.fixtures.fake_datasource import FakeDataSource
from tests.test_agents.test_investigator import LLM, ScriptedLLM, good_answer
from tests.test_services.test_diagnosis_pipeline import RESTART, Env, confident


class Mem:
    """Client Langfuse thật, xuất span vào bộ nhớ."""

    def __init__(self):
        from langfuse import Langfuse

        self.exporter = InMemorySpanExporter()
        self.client = Langfuse(
            public_key=f"pk-lf-test-{uuid.uuid4().hex[:8]}",  # SDK giữ singleton theo public key
            secret_key="sk-lf-test",
            base_url="http://127.0.0.1:9",
            span_exporter=self.exporter,
            mask=lambda *, data, **_: tracing.redact(data),
        )
        self.client._get_project_id = lambda: "proj-test"  # URL trace cần project id (gọi API): giả

    def spans(self) -> list:
        self.client.flush()
        return list(self.exporter.get_finished_spans())

    def by_name(self) -> dict:
        return {s.name: s for s in self.spans()}


@pytest.fixture
def mem(monkeypatch: pytest.MonkeyPatch):
    m = Mem()
    monkeypatch.setattr(tracing, "get_langfuse", lambda: m.client)
    yield m
    m.client.shutdown()


@pytest.fixture
def off(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tracing, "get_langfuse", lambda: None)


def attr_json(span, key: str):
    return json.loads(span.attributes[key])


def diag(llm, *, config=LLM, **kw):
    return asyncio.run(
        diagnose(FakeDataSource(), incident_id="inc-t", mode="replay", config=config,
                 investigator=make_llm_investigator(llm), **kw)
    )


def comparable(rca) -> dict:
    return rca.model_dump(exclude={"started_at", "finished_at", "elapsed_s", "trace_id", "trace_url"})


# ---------------- no-op ----------------
def test_noop_without_keys(off) -> None:
    async def chat(messages):
        return LLMReply(content="{}")

    assert tracing.traced_chat(chat) is chat
    with tracing.diagnosis_trace("inc-x", mode="live") as t, tracing.observe("x") as sp:
        assert not t and not sp
        sp.update(output={"a": 1})  # không lỗi
    assert tracing.current_trace_ref() == {"trace_id": None, "trace_url": None}
    rca = diag(ScriptedLLM(good_answer))
    assert rca.trace_id is None and rca.trace_url is None and rca.confidence != "uncertain"


def test_get_langfuse_none_by_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing, "get_settings", lambda: Settings(_env_file=None))
    tracing.get_langfuse.cache_clear()
    try:
        assert tracing.get_langfuse() is None
        tracing.flush()  # không có client: không làm gì
    finally:
        tracing.get_langfuse.cache_clear()


# ---------------- một trace / lần chẩn đoán ----------------
def test_diagnose_trace_tree_session_metadata(mem: Mem) -> None:
    rca = diag(ScriptedLLM(good_answer), split="dev")
    spans = mem.by_name()

    assert {"diagnose", "topology", "ranking", "investigate", "collect", "attempt-1", "llm", "grounding"} <= set(spans)
    root = spans["diagnose"]
    assert root.parent is None
    assert {format(s.context.trace_id, "032x") for s in spans.values()} == {rca.trace_id}
    assert rca.trace_url == f"http://127.0.0.1:9/project/proj-test/traces/{rca.trace_id}"

    # session = incident id, tag + metadata trên mọi span của trace
    for s in spans.values():
        assert s.attributes["session.id"] == "inc-t"
        assert tuple(s.attributes["langfuse.trace.tags"]) == ("replay", "dev")
    meta = {k.rsplit(".", 1)[1]: json.loads(v) for k, v in root.attributes.items() if k.startswith("langfuse.trace.metadata.")}
    assert meta == {"mode": "replay", "split": "dev", "release": "dev", "commit": "unknown", "model": "gpt-6-luna", "runs": "1"}
    assert attr_json(root, "langfuse.observation.output")["root_cause"] == rca.root_cause

    # cây: investigate → collect / attempt-1 → llm
    def parent(name):
        return spans[name].parent.span_id

    assert parent("collect") == spans["investigate"].context.span_id
    assert parent("attempt-1") == spans["investigate"].context.span_id
    assert parent("llm") == spans["attempt-1"].context.span_id
    for name in ("topology", "ranking", "investigate", "grounding"):
        assert parent(name) == root.context.span_id
    assert len(attr_json(spans["ranking"], "langfuse.observation.output")) == len(rca.top5)
    assert attr_json(spans["grounding"], "langfuse.observation.output")["confidence"] == rca.confidence


def test_generation_usage_and_cost_match_backend(mem: Mem) -> None:
    class Cached(ScriptedLLM):
        async def __call__(self, messages):
            r = await super().__call__(messages)
            return LLMReply(content=r.content, input_tokens=12_000, output_tokens=700, cached_input_tokens=4_000,
                            cost_usd=0.0123, model="gpt-6-luna")

    # lần 1 JSON hỏng → lần 2 đúng: 2 generation, cost cộng lại = cost backend của incident
    rca = diag(Cached(lambda m: "không phải json", good_answer))
    gens = [s for s in mem.spans() if s.attributes.get("langfuse.observation.type") == "generation"]
    assert len(gens) == 2
    for g in gens:
        assert attr_json(g, "langfuse.observation.usage_details") == {"input": 8_000, "input_cached_tokens": 4_000, "output": 700}
        assert g.attributes["langfuse.observation.model.name"] == "gpt-6-luna"
    total = sum(attr_json(g, "langfuse.observation.cost_details")["total"] for g in gens)
    assert total == pytest.approx(rca.cost_usd) == pytest.approx(0.0246)
    assert sorted(json.loads(g.attributes["langfuse.observation.metadata.call"]) for g in gens) == [1, 2]

    spans = mem.by_name()
    assert spans["attempt-1"].attributes["langfuse.observation.level"] == "WARNING"
    assert attr_json(spans["attempt-2"], "langfuse.observation.output")["valid"] is True


def test_budget_cap_independent_of_langfuse(mem: Mem, monkeypatch: pytest.MonkeyPatch) -> None:
    on = diag(ScriptedLLM(good_answer, cost=1.5))
    assert (on.confidence, on.uncertain_reason, on.recommendation) == ("uncertain", "budget_exceeded", None)
    g = mem.by_name()["grounding"]
    assert g.attributes["langfuse.observation.level"] == "WARNING"
    assert attr_json(g, "langfuse.observation.output")["uncertain_reason"] == "budget_exceeded"

    monkeypatch.setattr(tracing, "get_langfuse", lambda: None)
    off_ = diag(ScriptedLLM(good_answer, cost=1.5))
    assert comparable(off_) == comparable(on)


def test_timeout_marks_span_error_and_trace_still_exported(mem: Mem) -> None:
    async def slow(ctx):
        await asyncio.sleep(5)

    rca = asyncio.run(diagnose(FakeDataSource(), incident_id="inc-slow", mode="replay",
                               config=DiagnoseConfig(model="gpt-6-luna", timeout_s=0.05), investigator=slow))
    assert rca.uncertain_reason == "timeout" and rca.trace_id
    spans = mem.by_name()
    assert spans["investigate"].attributes["langfuse.observation.level"] == "ERROR"
    assert spans["diagnose"].parent is None


def test_redacts_secrets_in_llm_input(mem: Mem) -> None:
    async def chat(messages):
        return LLMReply(content='{"note": "token: abcdefghijklmnopqrstuvwxyz0123"}', input_tokens=10, output_tokens=5)

    traced = tracing.traced_chat(chat)
    with tracing.diagnosis_trace("inc-r", mode="live"):
        asyncio.run(traced([{"role": "user", "content": "log: key sk-abcdefghijklmnopqrstuv postgresql://u:p@db/x"}]))
    gen = mem.by_name()["llm"]
    raw = gen.attributes["langfuse.observation.input"] + gen.attributes["langfuse.observation.output"]
    assert "sk-abcdefghijklmnopqrstuv" not in raw and "postgresql://" not in raw and "abcdefghijklmnopqrstuvwxyz0123" not in raw
    assert "[REDACTED]" in raw


# ---------------- Langfuse hỏng không làm hỏng chẩn đoán ----------------
class Broken:
    def start_as_current_observation(self, **_):
        raise RuntimeError("langfuse down")

    def get_trace_url(self, **_):
        raise RuntimeError("langfuse down")

    def flush(self):
        raise RuntimeError("langfuse down")


def test_broken_langfuse_does_not_change_result(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing, "get_langfuse", lambda: None)
    baseline = diag(ScriptedLLM(good_answer))
    monkeypatch.setattr(tracing, "get_langfuse", lambda: Broken())
    broken = diag(ScriptedLLM(good_answer))
    assert comparable(broken) == comparable(baseline)
    tracing.flush()


def test_exception_in_body_propagates_and_marks_error(mem: Mem) -> None:
    with pytest.raises(ValueError), tracing.diagnosis_trace("inc-e", mode="live"), tracing.observe("step"):
        raise ValueError("boom")
    spans = mem.by_name()
    assert spans["step"].attributes["langfuse.observation.level"] == "ERROR"
    assert "boom" in spans["step"].attributes["langfuse.observation.status_message"]


def test_nested_diagnosis_trace_is_child_span(mem: Mem) -> None:
    with tracing.diagnosis_trace("inc-n", mode="live", name="incident", as_type="chain"):
        with tracing.diagnosis_trace("inc-n", mode="live") as inner:
            assert inner
    spans = mem.by_name()
    assert spans["incident"].parent is None
    assert spans["diagnose"].parent.span_id == spans["incident"].context.span_id
    assert spans["diagnose"].attributes["session.id"] == "inc-n"


# ---------------- pipeline live: trace bao cả chẩn đoán + tạo đề xuất ----------------
def test_pipeline_trace_covers_diagnosis_and_proposal(mem: Mem) -> None:
    env = Env(lambda iid: confident(iid, RESTART))
    iid = env.open()
    env.pipeline.on_incident_created(iid)
    inc = env.incidents.get_incident(iid)
    assert inc.status == "awaiting_approval"

    spans = mem.by_name()
    root = spans["incident"]
    assert root.parent is None and root.attributes["session.id"] == iid
    assert json.loads(root.attributes["langfuse.trace.metadata.mode"]) == "live"
    out = attr_json(spans["propose"], "langfuse.observation.output")
    assert out["outcome"] == "created" and out["status"] == "draft" and out["dry_run"]["ok"] is True
    assert attr_json(root, "langfuse.observation.output")["outcome"] == "awaiting_approval"
    # diagnose_fn giả không đi qua diagnose(): pipeline vẫn gắn trace vào rca để dashboard link
    assert inc.rca.trace_id == format(root.context.trace_id, "032x")
    assert inc.rca.trace_url.endswith(inc.rca.trace_id)


def test_pipeline_real_diagnose_in_thread_stays_in_one_trace(mem: Mem, monkeypatch: pytest.MonkeyPatch) -> None:
    """Thread nền + event loop riêng (run_diagnose) + asyncio.to_thread: mọi span vẫn chung một trace."""
    import src.agents.diagnose as diagnose_mod

    monkeypatch.setattr(diagnose_mod.DiagnoseConfig, "from_settings", classmethod(lambda cls, **kw: LLM))
    monkeypatch.setattr(diagnose_mod, "default_investigator", lambda config=None: make_llm_investigator(ScriptedLLM(good_answer)))
    env = Env()

    def runner(fn):
        t = threading.Thread(target=fn)
        t.start()
        t.join(30)

    def diagnose_fn(ds, *, window, **kw):  # cửa sổ có dữ liệu của FakeDataSource, không phải quanh lúc mở incident
        return run_diagnose(ds, window=ds.window(), **kw)

    env.pipeline = DiagnosisPipeline(env.incidents, env.proposals, FakeDataSource, diagnose_fn=diagnose_fn,
                                     runner=runner)
    res = env.incidents.ingest(Alert(source="alertmanager", dedup_key="fp-t", name="HighLatency",
                                     service="paymentservice"))
    env.pipeline.on_incident_created(res.incident.id)

    spans = mem.spans()
    names = {s.name for s in spans}
    assert {"incident", "diagnose", "topology", "ranking", "investigate", "collect", "llm", "grounding", "propose"} <= names
    assert len({s.context.trace_id for s in spans}) == 1
    inc = env.incidents.get_incident(res.incident.id)
    assert inc.rca is not None and inc.rca.trace_id == format(spans[0].context.trace_id, "032x")
