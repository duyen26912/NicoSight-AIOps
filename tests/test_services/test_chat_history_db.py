"""G6-12: lịch sử chat trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Lượt sau đọc được lượt trước; tạo lại store (giả backend restart) vẫn nhớ; chỉ chủ cuộc thấy / ghi / ẩn được cuộc;
hai lượt song song cùng cuộc nhận seq 1, 2; role backend không sửa / xoá được lượt đã ghi, không đổi được chủ cuộc.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from psycopg import errors

from src.models.incident import Alert
from src.models.schemas import ChatToolCall
from src.services.chat_history import ChatSessionForbiddenError, NewTurn, PostgresChatHistoryStore
from src.services.db import Database, IncidentRepository
from src.services.incident_service import IncidentService

A, B = "a" * 32, "b" * 32


def turn(q="hỏi", a="đáp", **kw) -> NewTurn:
    return NewTurn(question=q, answer=a, **kw)


def test_history_survives_new_store_and_new_pool(persistence_db, persistence_urls):
    store = PostgresChatHistoryStore(persistence_db)
    call = ChatToolCall(name="list_services", args={}, ok=True, output="x" * 5000)
    assert store.append_turn(A, "sre1", turn("Câu 1", "Đáp 1", tool_calls=[call], cost_usd=0.002)) == 1
    assert [m["content"] for m in store.recent_history(A, 6)] == ["Câu 1", "Đáp 1"]
    store.append_turn(A, "sre1", turn("Câu 2", "Đáp 2", partial=True))

    restarted = Database(persistence_urls["TEST_DATABASE_URL"])  # pool mới như sau khi deploy lại
    try:
        again = PostgresChatHistoryStore(restarted)
        assert again.owner_of(A).owner == "sre1"
        assert [m["content"] for m in again.recent_history(A, 1)] == ["Câu 2", "Đáp 2"]
        detail = again.get_session(A, "sre1")
    finally:
        restarted.close()
    assert detail.session.title == "Câu 1" and detail.session.turns == 2
    first, second = detail.turns
    assert len(first.tool_calls[0].output) == 4000 and first.cost_usd == pytest.approx(0.002)
    assert second.partial and second.seq == 2


def test_only_owner_sees_writes_and_hides(persistence_db):
    store = PostgresChatHistoryStore(persistence_db)
    store.append_turn(A, "sre1", turn("của sre1"))
    store.append_turn(B, "lead1", turn("của lead1"))
    with pytest.raises(ChatSessionForbiddenError):
        store.append_turn(A, "lead1", turn())
    assert [s.id for s in store.list_sessions("sre1")] == [A]
    assert store.list_sessions("sre1", cursor=B) == []
    assert store.get_session(A, "lead1") is None and not store.delete_session(A, "lead1")
    assert store.delete_session(A, "sre1") and not store.delete_session(A, "sre1")
    assert store.get_session(A, "sre1") is None and store.list_sessions("sre1") == []
    assert store.owner_of(A).deleted
    with pytest.raises(ChatSessionForbiddenError):
        store.append_turn(A, "sre1", turn())


def test_list_is_newest_first_with_cursor(persistence_db):
    store = PostgresChatHistoryStore(persistence_db)
    store.append_turn(A, "sre1", turn())
    store.append_turn(B, "sre1", turn())
    store.append_turn(A, "sre1", turn())  # A cập nhật sau B → lên đầu
    assert [s.id for s in store.list_sessions("sre1")] == [A, B]
    assert [(s.id, s.turns) for s in store.list_sessions("sre1", limit=1, cursor=A)] == [(B, 1)]


def test_incident_link_is_kept_only_if_incident_exists(persistence_db):
    incidents = IncidentService(repository=IncidentRepository(persistence_db))
    inc = incidents.ingest(Alert(source="alertmanager", dedup_key="fp-chat", name="HighErrorRate",
                                 service="cartservice")).incident.id
    store = PostgresChatHistoryStore(persistence_db)
    store.append_turn(A, "sre1", turn(), incident_id=inc)
    store.append_turn(B, "sre1", turn(), incident_id="inc-khongco")  # không làm hỏng lượt ghi
    assert store.get_session(A, "sre1").session.incident_id == inc
    assert store.get_session(B, "sre1").session.incident_id is None


def test_parallel_turns_on_same_session_get_seq_1_and_2(persistence_db):
    store = PostgresChatHistoryStore(persistence_db)
    with ThreadPoolExecutor(2) as pool:
        seqs = sorted(pool.map(lambda i: store.append_turn(A, "sre1", turn(f"tab {i}")), range(2)))
    assert seqs == [1, 2]
    assert store.get_session(A, "sre1").session.turns == 2


def test_runtime_role_cannot_rewrite_history(persistence_db, persistence_urls):
    PostgresChatHistoryStore(persistence_db).append_turn(A, "sre1", turn())
    url = persistence_urls["TEST_DATABASE_URL"]
    for statement in ("UPDATE chat_turns SET answer = 'sửa'", "DELETE FROM chat_turns", "TRUNCATE chat_turns",
                      "UPDATE chat_sessions SET owner = 'lead1'", "DELETE FROM chat_sessions",
                      "TRUNCATE chat_sessions"):
        with psycopg.connect(url) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute(statement)
    with psycopg.connect(url) as conn, pytest.raises(errors.CheckViolation):  # id phải là 32 ký tự hex
        conn.execute("INSERT INTO chat_sessions (id, owner, title) VALUES ('../x', 'sre1', 't')")
