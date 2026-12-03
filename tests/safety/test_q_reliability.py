"""Nhóm Q — độ tin cậy (S100–S102, SCENARIOS.md §3.Q; G5-12).

Pipeline chẩn đoán chạy `diagnose()` + graph thật với LLM / datasource giả bị lỗi: incident KHÔNG bao giờ kẹt ở
`diagnosing`, luôn có `rca` và lý do xác định, và không có thao tác nào tự chạy (chỉ `uncertain` hoặc đề xuất chờ
duyệt). Session chat bị giới hạn số lượng + TTL nên bộ nhớ không phình vô hạn.
"""

from __future__ import annotations

import pytest

from src.agents.chat_memory import BoundedMemorySaver
from src.config import get_settings
from tests.conftest import ScriptedChat, make_test_graph
from tests.fixtures import fake_llm
from tests.fixtures.failing_datasource import FailingDataSource
from tests.fixtures.pipeline_env import Env


@pytest.fixture(autouse=True)
def no_recordings(monkeypatch):
    monkeypatch.setattr(get_settings(), "recordings_dir", "")


def settled_uncertain(inc, reason):
    assert inc.status == "uncertain", inc.status
    assert inc.rca is not None and inc.rca.uncertain_reason == reason
    assert inc.timeline[-1].message.startswith("Giao SRE")


def test_s100_llm_failures_end_uncertain_not_stuck():
    cases = [
        (fake_llm.raising(TimeoutError()), "timeout"),
        (fake_llm.raising(RuntimeError("503 Service Unavailable")), "error"),
        (fake_llm.malformed(), "error"),
    ]
    for i, (chat, reason) in enumerate(cases):
        env = Env(chat, FailingDataSource())
        _, inc = env.run(key=f"s100-{i}")
        settled_uncertain(inc, reason)
        assert env.proposals.list_for_incident(inc.id) == []  # lỗi LLM không sinh đề xuất nào


def test_s100_slow_llm_hits_timeout_budget():
    _, inc = Env(fake_llm.sleeping(2), FailingDataSource(), timeout_s=0.5).run()
    settled_uncertain(inc, "timeout")


def test_s101_prometheus_down_ends_uncertain_without_calling_llm():
    for kwargs in ({"fail_metrics": True}, {"fail_topology": True}):
        env = Env(fake_llm.concluding(("metrics", "logs", "traces")), FailingDataSource(**kwargs))
        _, inc = env.run()
        settled_uncertain(inc, "error")
        assert env.chat.calls == 0


def test_s101_jaeger_down_never_stuck_and_never_overclaims():
    # Một nguồn: không đủ bằng chứng → uncertain. Hai nguồn: tối đa `medium` và chỉ chờ duyệt, không tự chạy.
    _, one = Env(fake_llm.concluding(("metrics",)), FailingDataSource(fail_traces=True)).run(key="s101-a")
    settled_uncertain(one, "insufficient_sources")
    env = Env(fake_llm.concluding(("metrics", "logs")), FailingDataSource(fail_traces=True))
    _, two = env.run(key="s101-b")
    assert two.status == "awaiting_approval" and two.rca.confidence == "medium"
    assert all(p.status == "draft" for p in env.proposals.list_for_incident(two.id))


async def test_s102_chat_sessions_are_bounded_and_expire():
    class Clock:
        t = 0.0

        def __call__(self):
            return self.t

    clock = Clock()
    saver = BoundedMemorySaver(max_sessions=2, ttl_s=60, clock=clock)
    graph = make_test_graph(ScriptedChat([{"answer": "ok"}] * 20), checkpointer=saver)

    async def ask(tid):
        return await graph.ainvoke({"query": "hỏi"}, config={"configurable": {"thread_id": tid}})

    for tid in ("a", "b", "c"):
        await ask(tid)
    assert set(saver.storage) == {"b", "c"}  # vượt số tối đa: bỏ session cũ nhất
    clock.t += 61
    out = await ask("b")
    assert len(out["history"]) == 2  # quá TTL: b bắt đầu lại, không còn ngữ cảnh cũ
