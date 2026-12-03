"""G5-02: sổ chi phí LLM (`src/services/llm_usage.py`), không cần DB / mạng.

Ghi đúng ngữ cảnh theo scope, ghi cả lượt lỗi, ghi sổ lỗi không làm hỏng lời gọi LLM, tổng hợp đúng (theo ngày giờ địa
phương, thành phần, incident, câu chat, phân vị), và hai chỗ gọi model thật (`openai_chat`, `OpenAIEmbedder.embed`)
đều ghi sổ.
"""

from __future__ import annotations

import asyncio
import sys
import types
from datetime import UTC, datetime, timedelta

import pytest

from src.agents.llm_client import LLMReply
from src.config import Settings
from src.services import llm_usage
from src.services.llm_usage import MemoryLedger, UsageEvent, summarize, usage_scope, use_ledger

NOW = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)  # 10:00 giờ VN ngày 02/12


def ev(cost: float, *, at: datetime = NOW, component: str = "rca", kind: str = "llm", ok: bool = True, **kw) -> UsageEvent:
    return UsageEvent(kind=kind, model=kw.pop("model", "gpt-6-luna"), ok=ok, component=component, at=at,
                      cost_usd=cost, input_tokens=kw.pop("tin", 100), output_tokens=kw.pop("tout", 10), **kw)


def settings(**kw) -> Settings:
    return Settings(_env_file=None, llm_daily_budget_usd=kw.pop("budget", 1.0), **kw)


# ---------------------------------------------------------------- ghi sổ


def test_record_takes_context_from_scope():
    ledger = MemoryLedger()
    with use_ledger(ledger):
        llm_usage.record(ev(0.01, component="ignored"))
        with usage_scope("chat", session_id="s1", request_id="q1", username="sre1"):
            llm_usage.record(ev(0.02))
            with usage_scope("rca", incident_id="inc-1", request_id="inc-1:1"):
                llm_usage.record(ev(0.03))
            llm_usage.record(ev(0.04))
    got = ledger.events(NOW - timedelta(days=1), NOW + timedelta(days=1))
    assert [(e.component, e.session_id, e.incident_id, e.username) for e in got] == [
        ("other", None, None, None),
        ("chat", "s1", None, "sre1"),
        ("rca", None, "inc-1", None),
        ("chat", "s1", None, "sre1"),
    ]


async def test_scope_reaches_threads_and_tasks():
    ledger = MemoryLedger()
    with use_ledger(ledger), usage_scope("rca", incident_id="inc-9"):
        await asyncio.gather(llm_usage.arecord(ev(0.01)), asyncio.to_thread(llm_usage.record, ev(0.02)))
    assert {e.incident_id for e in ledger.events(NOW - timedelta(days=1), NOW + timedelta(days=1))} == {"inc-9"}


def test_ledger_failure_never_raises_and_is_counted():
    class Broken:
        storage = "postgres"

        def add(self, event):
            raise RuntimeError("db down")

    before = llm_usage.unrecorded_events()
    with use_ledger(Broken()):
        llm_usage.record(ev(0.01))
    assert llm_usage.unrecorded_events() == before + 1


def test_memory_ledger_is_bounded():
    ledger = MemoryLedger(max_events=3)
    for i in range(5):
        ledger.add(ev(float(i)))
    assert [e.cost_usd for e in ledger.events(NOW - timedelta(days=1), NOW + timedelta(days=1))] == [2.0, 3.0, 4.0]


# ---------------------------------------------------------------- hai chỗ gọi model thật


class _Usage:
    prompt_tokens, completion_tokens, prompt_tokens_details = 1000, 200, None


def _fake_openai(monkeypatch, *, fail: bool = False):
    """Thay module `openai` bằng client giả: chat completion và embeddings."""

    class Raw:
        headers: dict = {}

        def parse(self):
            msg = types.SimpleNamespace(content='{"ok": true}', tool_calls=None)
            return types.SimpleNamespace(usage=_Usage(), model="gpt-6-luna", choices=[types.SimpleNamespace(message=msg)])

    class Completions:
        class with_raw_response:  # noqa: N801 — giống SDK
            @staticmethod
            async def create(**kw):
                if fail:
                    raise TimeoutError("chậm")
                return Raw()

    class Embeddings:
        @staticmethod
        def create(model, input):
            if fail:
                raise ConnectionError("mất mạng")
            data = [types.SimpleNamespace(index=i, embedding=[0.0] * 1536) for i in range(len(input))]
            return types.SimpleNamespace(data=data, usage=types.SimpleNamespace(prompt_tokens=50 * len(input)))

    class Client:
        def __init__(self, **kw):
            self.chat = types.SimpleNamespace(completions=Completions())
            self.embeddings = Embeddings()

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(AsyncOpenAI=Client, OpenAI=Client))


async def test_openai_chat_records_success_with_scope(monkeypatch):
    from src.agents.llm_client import openai_chat

    _fake_openai(monkeypatch)
    ledger = MemoryLedger()
    s = settings(openai_api_key="sk-test")
    with use_ledger(ledger), usage_scope("rca", incident_id="inc-1", request_id="inc-1:1"):
        reply = await openai_chat(s)([{"role": "user", "content": "x"}])
    [e] = ledger.events(datetime.now(UTC) - timedelta(minutes=1), datetime.now(UTC) + timedelta(minutes=1))
    assert e.kind == "llm" and e.ok and e.component == "rca" and e.incident_id == "inc-1"
    assert (e.input_tokens, e.output_tokens) == (1000, 200)
    assert e.cost_usd == pytest.approx(reply.cost_usd) and e.cost_usd > 0
    assert e.latency_ms is not None and e.latency_ms >= 0


async def test_openai_chat_records_failure_and_reraises(monkeypatch):
    from src.agents.llm_client import openai_chat

    _fake_openai(monkeypatch, fail=True)
    ledger = MemoryLedger()
    with use_ledger(ledger), pytest.raises(TimeoutError):
        await openai_chat(settings(openai_api_key="sk-test"))([{"role": "user", "content": "x"}])
    [e] = ledger.events(datetime.now(UTC) - timedelta(minutes=1), datetime.now(UTC) + timedelta(minutes=1))
    assert not e.ok and e.error == "TimeoutError" and e.cost_usd == 0


async def test_openai_chat_still_works_when_ledger_broken(monkeypatch):
    from src.agents.llm_client import openai_chat

    class Broken:
        storage = "postgres"

        def add(self, event):
            raise RuntimeError("db down")

    _fake_openai(monkeypatch)
    with use_ledger(Broken()):
        reply = await openai_chat(settings(openai_api_key="sk-test"))([{"role": "user", "content": "x"}])
    assert reply.content == '{"ok": true}'


def test_embedder_records_each_batch(monkeypatch):
    from src.services.vector_store import OpenAIEmbedder

    _fake_openai(monkeypatch)
    ledger = MemoryLedger()
    emb = OpenAIEmbedder(settings(openai_api_key="sk-test", llm_price_embedding_per_mtok=0.02))
    with use_ledger(ledger), usage_scope("ingest"):
        batch = emb.embed(["a"] * (OpenAIEmbedder.BATCH + 1))
    got = ledger.events(datetime.now(UTC) - timedelta(minutes=1), datetime.now(UTC) + timedelta(minutes=1))
    assert [(e.kind, e.component, e.input_tokens) for e in got] == [
        ("embedding", "ingest", 50 * OpenAIEmbedder.BATCH), ("embedding", "ingest", 50)]
    assert sum(e.cost_usd for e in got) == pytest.approx(batch.cost_usd)


def test_embedder_records_failure(monkeypatch):
    from src.services.vector_store import OpenAIEmbedder

    _fake_openai(monkeypatch, fail=True)
    ledger = MemoryLedger()
    with use_ledger(ledger), pytest.raises(ConnectionError):
        OpenAIEmbedder(settings(openai_api_key="sk-test")).embed(["a"])
    [e] = ledger.events(datetime.now(UTC) - timedelta(minutes=1), datetime.now(UTC) + timedelta(minutes=1))
    assert e.kind == "embedding" and not e.ok and e.error == "ConnectionError"


def test_llm_event_from_reply():
    e = llm_usage.llm_event(LLMReply(content="", input_tokens=5, output_tokens=2, cached_input_tokens=3,
                                     cost_usd=0.5, model="m"), latency_ms=12)
    assert (e.model, e.input_tokens, e.cached_input_tokens, e.output_tokens, e.cost_usd, e.latency_ms) == (
        "m", 5, 3, 2, 0.5, 12)


# ---------------------------------------------------------------- tổng hợp


def test_percentile_nearest_rank():
    assert llm_usage.percentile([], 0.5) == 0
    assert llm_usage.percentile([3, 1, 2], 0.5) == 2
    assert llm_usage.percentile(list(range(1, 11)), 0.9) == 9
    assert llm_usage.percentile([7], 0.9) == 7


def test_days_bucket_by_local_time_and_zero_filled():
    # 23:30 UTC ngày 30/11 = 06:30 ngày 01/12 giờ VN; 16:59 UTC ngày 29/11 = 23:59 ngày 29/11 giờ VN (ngoài 3 ngày).
    events = [ev(0.1, at=datetime(2026, 11, 30, 23, 30, tzinfo=UTC)),
              ev(0.2, at=datetime(2026, 11, 29, 16, 59, tzinfo=UTC)),
              ev(0.3, at=NOW, component="chat", session_id="s", request_id="q", username="sre1")]
    out = summarize(events, now=NOW, days=3, settings=settings(), storage="memory")
    assert out.start == datetime(2026, 11, 30, 0, 0, tzinfo=out.start.tzinfo) and out.start.utcoffset() == timedelta(hours=7)
    assert [(str(d.date), d.cost_usd) for d in out.by_day] == [("2026-11-30", 0), ("2026-12-01", 0.1), ("2026-12-02", 0.3)]
    assert out.by_day[2].by_component == {"chat": 0.3}
    assert out.totals.calls == 2 and out.totals.cost_usd == pytest.approx(0.4)


def test_budget_status():
    out = summarize([ev(0.6), ev(0.6)], now=NOW, days=1, settings=settings(budget=1.0), storage="memory")
    assert out.budget.today_cost_usd == pytest.approx(1.2) and out.budget.over_budget and out.budget.today_ratio == 1.2
    out = summarize([ev(0.6)], now=NOW, days=1, settings=settings(budget=0), storage="memory")
    assert out.budget.today_ratio is None and not out.budget.over_budget


def test_groups_incidents_questions_and_latency():
    events = [
        ev(0.01, incident_id="inc-a", request_id="inc-a:1", latency_ms=1000),
        ev(0.02, incident_id="inc-a", request_id="inc-a:2", latency_ms=3000),
        ev(0.05, incident_id="inc-b", request_id="inc-b:1", latency_ms=2000),
        ev(0.0, ok=False, incident_id="inc-b", request_id="inc-b:1", latency_ms=90000, error="TimeoutError"),
        ev(0.001, kind="embedding", model="text-embedding-3-small", incident_id="inc-b", request_id="inc-b:1"),
        ev(0.004, component="chat", session_id="s1", request_id="q1", username="sre1", latency_ms=500),
        ev(0.006, component="chat", session_id="s1", request_id="q1", username="sre1", latency_ms=700),
        ev(0.002, component="chat", session_id="s2", request_id="q2", username="lead1", latency_ms=600),
        ev(0.0001, component="ingest", kind="embedding", model="text-embedding-3-small"),
    ]
    out = summarize(events, now=NOW, days=7, settings=settings(), storage="memory")
    assert [(c.incident_id, c.cost_usd, c.runs, c.calls) for c in out.top_incidents] == [
        ("inc-b", 0.051, 1, 3), ("inc-a", 0.03, 2, 2)]
    assert (out.per_incident_usd.count, out.per_incident_usd.p50, out.per_incident_usd.max) == (2, 0.03, 0.051)
    assert [(u.username, u.cost_usd, u.questions, u.calls) for u in out.chat_by_user] == [
        ("sre1", 0.01, 1, 2), ("lead1", 0.002, 1, 1)]
    assert (out.per_chat_question_usd.count, out.per_chat_question_usd.p90) == (2, 0.01)
    assert [g.key for g in out.by_component] == ["rca", "chat", "ingest"]
    assert {g.key: g.calls for g in out.by_kind} == {"llm": 7, "embedding": 2}
    assert out.totals.failed_calls == 1
    # latency chỉ tính chat completion thành công: lượt timeout 90 s không kéo p90 lên
    assert out.llm_latency_ms.count == 6 and out.llm_latency_ms.max == 3000


def test_summary_rejects_days_out_of_range():
    with pytest.raises(ValueError):
        summarize([], now=NOW, days=0, settings=settings(), storage="memory")
    with pytest.raises(ValueError):
        summarize([], now=NOW, days=32, settings=settings(), storage="memory")


def test_summary_reads_window_from_ledger():
    ledger = MemoryLedger()
    ledger.add(ev(0.1, at=NOW - timedelta(days=10)))
    ledger.add(ev(0.2, at=NOW - timedelta(hours=1)))
    out = llm_usage.summary(7, now=NOW, settings=settings(), ledger=ledger)
    assert out.totals.cost_usd == pytest.approx(0.2) and out.storage == "memory"


# ---------------------------------------------------------------- G5-15: chi phí chat hôm nay của một người


def test_chat_cost_today_counts_only_chat_of_user_since_local_midnight():
    ledger = MemoryLedger()
    midnight = datetime(2026, 12, 1, 17, 0, tzinfo=UTC)  # 0 giờ VN ngày 02/12
    for e in [
        ev(0.01, component="chat", username="sre1", at=midnight),  # đúng 0 giờ: tính
        ev(0.02, component="chat", username="sre1", at=NOW),
        ev(9.0, component="chat", username="sre1", at=midnight - timedelta(seconds=1)),  # hôm qua
        ev(9.0, component="chat", username="sre1", at=NOW + timedelta(seconds=1)),  # sau `now`
        ev(9.0, component="chat", username="sre2", at=NOW),
        ev(9.0, component="rca", username="sre1", at=NOW),
        ev(9.0, component="ingest", username="sre1", at=NOW),
    ]:
        ledger.add(e)
    cost, reset_at = llm_usage.chat_cost_today("sre1", now=NOW, settings=settings(), ledger=ledger)
    assert cost == pytest.approx(0.03)
    assert reset_at == midnight + timedelta(days=1)
    other_tz = llm_usage.chat_cost_today("sre1", now=NOW, settings=settings(finops_utc_offset_hours=0), ledger=ledger)
    assert other_tz == (pytest.approx(0.02), datetime(2026, 12, 3, tzinfo=UTC))  # ngày UTC bắt đầu 07:00 giờ VN
