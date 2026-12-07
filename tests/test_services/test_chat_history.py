"""G6-12: store lịch sử chat bản bộ nhớ (dev / test không DB), cùng hành vi với bản Postgres
(`test_chat_history_db.py` chạy cùng các kiểm tra trên Postgres thật)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.models.schemas import ChatToolCall
from src.services.chat_history import (
    ChatSessionForbiddenError,
    MemoryChatHistoryStore,
    NewTurn,
    history_messages_from_turns,
    title_of,
)

A, B, C = "a" * 32, "b" * 32, "c" * 32


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 7, tzinfo=UTC)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t


def turn(q="hỏi", a="đáp", **kw) -> NewTurn:
    return NewTurn(question=q, answer=a, **kw)


@pytest.fixture
def store():
    return MemoryChatHistoryStore(clock=Clock())


def test_title_is_first_question_collapsed_and_cut():
    assert title_of("  Incident\n\nnào   đang mở?  ") == "Incident nào đang mở?"
    assert len(title_of("x" * 200)) == 60
    assert title_of("   ") == "Cuộc trò chuyện"


def test_history_messages_keep_finalize_format():
    assert history_messages_from_turns([("q1", "a1")]) == [{"role": "user", "content": "q1"},
                                                          {"role": "assistant", "content": "a1"}]


def test_append_then_recent_history_oldest_first_and_capped(store):
    assert store.owner_of(A) is None and store.recent_history(A, 6) == []
    for i in range(4):
        assert store.append_turn(A, "sre1", turn(f"q{i}", f"a{i}")) == i + 1
    assert store.owner_of(A).owner == "sre1" and not store.owner_of(A).deleted
    assert [m["content"] for m in store.recent_history(A, 2)] == ["q2", "a2", "q3", "a3"]
    assert store.recent_history(A, 0) == []


def test_other_owner_cannot_append(store):
    store.append_turn(A, "sre1", turn())
    with pytest.raises(ChatSessionForbiddenError):
        store.append_turn(A, "lead1", turn())
    assert store.get_session(A, "sre1").session.turns == 1


def test_session_keeps_first_question_title_and_incident(store):
    store.append_turn(A, "sre1", turn("Câu đầu"), incident_id="inc-1")
    store.append_turn(A, "sre1", turn("Câu sau"), incident_id="inc-2")
    s = store.get_session(A, "sre1").session
    assert (s.title, s.incident_id, s.turns) == ("Câu đầu", "inc-1", 2)


def test_tool_output_is_capped_when_stored(store):
    call = ChatToolCall(name="fetch_logs", args={"service": "x"}, ok=True, output="y" * 9000)
    store.append_turn(A, "sre1", turn(tool_calls=[call], partial=True, cost_usd=0.01))
    (t,) = store.get_session(A, "sre1").turns
    assert len(t.tool_calls[0].output) == 4000 and t.partial and t.cost_usd == 0.01


def test_list_only_own_newest_first_with_cursor(store):
    store.append_turn(A, "sre1", turn("A"))
    store.append_turn(B, "lead1", turn("B"))
    store.append_turn(C, "sre1", turn("C"))
    store.append_turn(A, "sre1", turn("A2"))  # A cập nhật sau C → lên đầu
    assert [s.id for s in store.list_sessions("sre1")] == [A, C]
    assert [s.id for s in store.list_sessions("sre1", limit=1)] == [A]
    assert [s.id for s in store.list_sessions("sre1", limit=1, cursor=A)] == [C]
    assert store.list_sessions("sre1", cursor=B) == []  # cursor là cuộc của người khác → trang rỗng
    assert [s.id for s in store.list_sessions("lead1")] == [B]


def test_get_and_delete_only_own(store):
    store.append_turn(A, "sre1", turn())
    assert store.get_session(A, "lead1") is None and not store.delete_session(A, "lead1")
    assert store.delete_session(A, "sre1")
    assert not store.delete_session(A, "sre1")  # đã ẩn
    assert store.get_session(A, "sre1") is None and store.list_sessions("sre1") == []
    assert store.owner_of(A).deleted
    with pytest.raises(ChatSessionForbiddenError):  # không ghi tiếp vào cuộc đã ẩn
        store.append_turn(A, "sre1", turn())
