"""G5-12: `BoundedMemorySaver` — số session tối đa + TTL, kể cả đường `astream` của production (routes.py).

Clock giả (không sleep thật); graph dựng bằng LLM giả + checkpointer truyền tường minh (không dùng `agent`
module-level vì nó mặc định 500 session).
"""

import pytest

from src.agents.chat_memory import BoundedMemorySaver
from src.config import Settings
from tests.conftest import ScriptedChat, make_test_graph


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def cfg(tid):
    return {"configurable": {"thread_id": tid}}


class Env:
    """Một graph + checkpointer; mỗi câu hỏi được LLM giả trả lời "ok"."""

    def __init__(self, *, max_sessions=500, ttl_s=60.0):
        self.clock = Clock()
        self.saver = BoundedMemorySaver(max_sessions=max_sessions, ttl_s=ttl_s, clock=self.clock)
        self.chat = ScriptedChat([{"answer": "ok"}] * 50)
        self.graph = make_test_graph(self.chat, checkpointer=self.saver)

    async def ask(self, tid, q="câu hỏi"):
        return await self.graph.ainvoke({"query": q}, config=cfg(tid))

    def stored(self) -> set[str]:
        return set(self.saver.storage)


async def test_evicts_oldest_session_when_over_max():
    env = Env(max_sessions=2)
    for tid in ("s1", "s2", "s3"):
        await env.ask(tid)
    assert env.stored() == {"s2", "s3"}
    out = await env.ask("s1", "hỏi lại")
    assert [m["content"] for m in out["history"]] == ["hỏi lại", "ok"]  # s1 mất ngữ cảnh cũ


async def test_session_expires_after_ttl():
    env = Env(ttl_s=60)
    await env.ask("a", "câu đầu")
    env.clock.t += 61
    out = await env.ask("a", "câu hai")
    assert [m["content"] for m in out["history"]] == ["câu hai", "ok"]


async def test_session_within_ttl_keeps_history():
    env = Env(ttl_s=60)
    await env.ask("a", "câu đầu")
    env.clock.t += 30
    out = await env.ask("a", "câu hai")
    assert [m["content"] for m in out["history"]] == ["câu đầu", "ok", "câu hai", "ok"]


async def test_recent_access_keeps_session():
    env = Env(max_sessions=2)
    await env.ask("a")
    await env.ask("b")
    await env.ask("a")  # a mới dùng lại → b thành cũ nhất
    await env.ask("c")
    assert env.stored() == {"a", "c"}


async def test_expired_session_removed_on_read_not_refreshed():
    env = Env(ttl_s=60)
    await env.ask("a")
    env.clock.t += 61
    assert await env.saver.aget_tuple(cfg("a")) is None
    # dữ liệu cũ đã bị xoá (storage là defaultdict nên key rỗng có thể được tạo lại khi đọc)
    assert not any(env.saver.storage.get("a", {}).values())
    assert not env.saver.writes and not env.saver.blobs


async def test_async_methods_go_through_bounded_paths():
    saver = BoundedMemorySaver(max_sessions=5, clock=Clock())
    await saver.aget_tuple(cfg("x"))
    assert "x" in saver._seen
    y = {"configurable": {"thread_id": "y", "checkpoint_ns": "", "checkpoint_id": "c1"}}
    await saver.aput_writes(y, [("k", 1)], "task")
    assert "y" in saver._seen
    from langgraph.checkpoint.base import empty_checkpoint

    await saver.aput({"configurable": {"thread_id": "z", "checkpoint_ns": ""}}, empty_checkpoint(), {"source": "input", "step": 0, "parents": {}}, {})
    assert list(saver._seen) == ["x", "y", "z"]


async def test_stream_path_respects_limit():
    clock = Clock()
    saver = BoundedMemorySaver(max_sessions=1, clock=clock)
    graph = make_test_graph(ScriptedChat([{"answer": "ok"}] * 5), checkpointer=saver)
    for tid in ("s1", "s2"):
        # đúng đường production (routes.py): astream với stream_mode tasks + updates
        async for _ in graph.astream({"query": "hỏi"}, config=cfg(tid), stream_mode=["tasks", "updates"]):
            pass
    assert set(saver.storage) == {"s2"}


def test_from_settings_reads_config():
    s = Settings(_env_file=None, chat_max_sessions=7, chat_session_ttl_minutes=3)
    saver = BoundedMemorySaver.from_settings(s)
    assert saver.max_sessions == 7 and saver.ttl_s == pytest.approx(180.0)
