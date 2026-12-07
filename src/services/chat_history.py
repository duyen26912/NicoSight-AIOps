"""Lịch sử chat trợ lý AI lâu dài (G6-12, PRD E.8): bảng `chat_sessions` + `chat_turns` (migration 013).

Một nguồn cho cả ngữ cảnh LLM lẫn lịch sử trên dashboard; thay checkpointer trong RAM (`BoundedMemorySaver`, mất khi
restart / quá TTL / quá số session). Không dùng `PostgresSaver` của langgraph: chỉ cần nhớ cặp hỏi / đáp đã che,
checkpoint langgraph nặng và khó làm API lịch sử.

Route (`src/api/routes.py`, `agents/` không import `api/`) dùng store theo luồng mỗi câu hỏi:
1. `owner_of(session_id)`: cuộc đã có mà không phải của người hỏi (hoặc đã ẩn) → 404, không gọi LLM.
2. `recent_history(session_id, CHAT_HISTORY_TURNS)` → `history` đưa vào input graph (graph không checkpointer).
3. Sau `final` (kể cả trả lời một phần do timeout, câu bị guardrail từ chối): `append_turn(...)` trong một
   transaction; khoá hàng session `FOR UPDATE` rồi `seq = max + 1`, hai tab gửi cùng lúc không đụng nhau.

Không có Postgres (máy dev, CI) → store trong bộ nhớ process (`MemoryChatHistoryStore`, cùng hành vi). Không tự xoá:
người dùng ẩn cuộc bằng `delete_session` (đặt `deleted_at`). Không lưu `incident_context` (route đọc lại mỗi lượt).
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol

from psycopg.types.json import Jsonb

from src.agents.nodes.runtime import TOOL_OUTPUT_CHARS
from src.config import Settings, get_settings
from src.models.schemas import ChatSessionDetail, ChatSessionSummary, ChatToolCall, ChatTurn

if TYPE_CHECKING:
    from src.services.db import Database

__all__ = [
    "TITLE_CHARS",
    "ChatHistoryStore",
    "chat_history_store_for",
    "memory_store",
    "ChatSessionForbiddenError",
    "MemoryChatHistoryStore",
    "NewTurn",
    "PostgresChatHistoryStore",
    "SessionOwner",
    "get_chat_history_store",
    "history_messages_from_turns",
    "title_of",
]

TITLE_CHARS = 60
DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 100
_SPACES = re.compile(r"\s+")


class ChatSessionForbiddenError(Exception):
    """Ghi vào cuộc không phải của mình / đã ẩn (route đã kiểm trước; chỉ xảy ra khi tranh chấp)."""


@dataclass(frozen=True)
class SessionOwner:
    owner: str
    deleted: bool = False


@dataclass(frozen=True)
class NewTurn:
    """Một lượt hỏi / đáp để ghi. `answer` là bản đã che (response của graph / câu trả lời timeout)."""

    question: str
    answer: str
    tool_calls: list[ChatToolCall] = field(default_factory=list)
    partial: bool = False
    cost_usd: float = 0.0


def title_of(question: str) -> str:
    """Tiêu đề cuộc = câu hỏi đầu, gộp khoảng trắng, cắt `TITLE_CHARS` ký tự."""
    return _SPACES.sub(" ", question).strip()[:TITLE_CHARS] or "Cuộc trò chuyện"


def stored_tool_calls(calls: list[ChatToolCall]) -> list[dict]:
    """ChatToolCall → JSON lưu DB; output đã che ở tool, cắt lại ≤ 4.000 ký tự cho chắc."""
    return [c.model_copy(update={"output": c.output[:TOOL_OUTPUT_CHARS]}).model_dump(mode="json") for c in calls]


def history_messages_from_turns(turns: list[tuple[str, str]]) -> list[dict]:
    """[(question, answer)] cũ → mới → `history` của graph: cùng dạng finalize dựng, nội dung đưa LLM giữ nguyên."""
    out: list[dict] = []
    for question, answer in turns:
        out += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    return out


def _limit(limit: int) -> int:
    return max(1, min(limit, MAX_LIST_LIMIT))


class ChatHistoryStore(Protocol):
    def owner_of(self, session_id: str) -> SessionOwner | None: ...

    def recent_history(self, session_id: str, turns: int) -> list[dict]: ...

    def append_turn(self, session_id: str, owner: str, turn: NewTurn, *, incident_id: str | None = None) -> int: ...

    def list_sessions(self, owner: str, *, limit: int = DEFAULT_LIST_LIMIT,
                      cursor: str | None = None) -> list[ChatSessionSummary]: ...

    def get_session(self, session_id: str, owner: str) -> ChatSessionDetail | None: ...

    def delete_session(self, session_id: str, owner: str) -> bool: ...


# ---------------- bộ nhớ process (dev / test không DB) ----------------
@dataclass
class _MemSession:
    id: str
    owner: str
    title: str
    incident_id: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None
    turns: list[ChatTurn] = field(default_factory=list)

    def summary(self) -> ChatSessionSummary:
        return ChatSessionSummary(id=self.id, title=self.title, incident_id=self.incident_id,
                                  created_at=self.created_at, updated_at=self.updated_at, turns=len(self.turns))


class MemoryChatHistoryStore:
    """Cùng hành vi với bản Postgres, giữ trong bộ nhớ process: restart là mất (chỉ dùng khi không có DATABASE_URL)."""

    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._clock = clock
        self._sessions: dict[str, _MemSession] = {}
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()

    def owner_of(self, session_id: str) -> SessionOwner | None:
        with self._lock:
            s = self._sessions.get(session_id)
            return SessionOwner(s.owner, s.deleted_at is not None) if s else None

    def recent_history(self, session_id: str, turns: int) -> list[dict]:
        if turns <= 0:
            return []
        with self._lock:
            s = self._sessions.get(session_id)
            rows = [(t.question, t.answer) for t in s.turns[-turns:]] if s else []
        return history_messages_from_turns(rows)

    def append_turn(self, session_id: str, owner: str, turn: NewTurn, *, incident_id: str | None = None) -> int:
        with self._lock:
            now = self._clock()
            s = self._sessions.get(session_id)
            if s is None:
                s = self._sessions[session_id] = _MemSession(session_id, owner, title_of(turn.question), incident_id,
                                                             now, now)
            if s.owner != owner or s.deleted_at is not None:
                raise ChatSessionForbiddenError(session_id)
            seq = len(s.turns) + 1
            s.turns.append(ChatTurn(seq=seq, question=turn.question, answer=turn.answer,
                                    tool_calls=[ChatToolCall.model_validate(c) for c in
                                                stored_tool_calls(turn.tool_calls)],
                                    partial=turn.partial, cost_usd=max(turn.cost_usd, 0.0), at=now))
            s.updated_at = now
            return seq

    def list_sessions(self, owner: str, *, limit: int = DEFAULT_LIST_LIMIT,
                      cursor: str | None = None) -> list[ChatSessionSummary]:
        with self._lock:
            mine = sorted((s for s in self._sessions.values() if s.owner == owner),
                          key=lambda s: (s.updated_at, s.id), reverse=True)
            if cursor is not None:
                after = next((s for s in mine if s.id == cursor), None)
                if after is None:
                    return []
                mine = [s for s in mine if (s.updated_at, s.id) < (after.updated_at, after.id)]
            return [s.summary() for s in mine if s.deleted_at is None][:_limit(limit)]

    def get_session(self, session_id: str, owner: str) -> ChatSessionDetail | None:
        with self._lock:
            s = self._sessions.get(session_id)
            if s is None or s.owner != owner or s.deleted_at is not None:
                return None
            return ChatSessionDetail(session=s.summary(), turns=list(s.turns))

    def delete_session(self, session_id: str, owner: str) -> bool:
        with self._lock:
            s = self._sessions.get(session_id)
            if s is None or s.owner != owner or s.deleted_at is not None:
                return False
            s.deleted_at = self._clock()
            return True


# ---------------- Postgres ----------------
_SUMMARY_COLUMNS = ("s.id, s.title, s.incident_id, s.created_at, s.updated_at, "
                    "(SELECT count(*) FROM chat_turns t WHERE t.session_id = s.id) AS turns")


def _summary(row) -> ChatSessionSummary:
    return ChatSessionSummary(id=row[0], title=row[1], incident_id=row[2], created_at=row[3], updated_at=row[4],
                              turns=row[5])


class PostgresChatHistoryStore:
    def __init__(self, database: Database):
        self.database = database

    def owner_of(self, session_id: str) -> SessionOwner | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT owner, deleted_at IS NOT NULL FROM chat_sessions WHERE id = %s",
                               (session_id,)).fetchone()
            return SessionOwner(row[0], row[1]) if row else None

    def recent_history(self, session_id: str, turns: int) -> list[dict]:
        if turns <= 0:
            return []
        with self.database.transaction() as conn:
            rows = conn.execute("SELECT question, answer FROM chat_turns WHERE session_id = %s "
                                "ORDER BY seq DESC LIMIT %s", (session_id, turns)).fetchall()
        return history_messages_from_turns([(r[0], r[1]) for r in reversed(rows)])

    def append_turn(self, session_id: str, owner: str, turn: NewTurn, *, incident_id: str | None = None) -> int:
        with self.database.transaction() as conn:
            # Cuộc mới: tạo hàng session (incident không còn → để trống, không làm hỏng lượt ghi). Cuộc đã có: bỏ qua.
            conn.execute(
                "INSERT INTO chat_sessions (id, owner, title, incident_id) "
                "VALUES (%s, %s, %s, (SELECT id FROM incidents WHERE id = %s)) ON CONFLICT (id) DO NOTHING",
                (session_id, owner, title_of(turn.question), incident_id),
            )
            row = conn.execute("SELECT owner, deleted_at FROM chat_sessions WHERE id = %s FOR UPDATE",
                               (session_id,)).fetchone()
            if row is None or row[0] != owner or row[1] is not None:
                raise ChatSessionForbiddenError(session_id)
            seq = conn.execute("SELECT coalesce(max(seq), 0) + 1 FROM chat_turns WHERE session_id = %s",
                               (session_id,)).fetchone()[0]
            conn.execute(
                "INSERT INTO chat_turns (session_id, seq, question, answer, tool_calls, partial, cost_usd) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (session_id, seq, turn.question, turn.answer, Jsonb(stored_tool_calls(turn.tool_calls)),
                 turn.partial, max(turn.cost_usd, 0.0)),
            )
            conn.execute("UPDATE chat_sessions SET updated_at = now() WHERE id = %s", (session_id,))
            return seq

    def list_sessions(self, owner: str, *, limit: int = DEFAULT_LIST_LIMIT,
                      cursor: str | None = None) -> list[ChatSessionSummary]:
        # Keyset theo (updated_at, id) của cuộc cuối trang trước; cursor không phải cuộc của mình → trang rỗng.
        with self.database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {_SUMMARY_COLUMNS} FROM chat_sessions s "
                "WHERE s.owner = %(owner)s AND s.deleted_at IS NULL AND (%(cursor)s::text IS NULL OR "
                "(s.updated_at, s.id) < (SELECT c.updated_at, c.id FROM chat_sessions c "
                "WHERE c.id = %(cursor)s AND c.owner = %(owner)s)) "
                "ORDER BY s.updated_at DESC, s.id DESC LIMIT %(limit)s",
                {"owner": owner, "cursor": cursor, "limit": _limit(limit)},
            ).fetchall()
        return [_summary(r) for r in rows]

    def get_session(self, session_id: str, owner: str) -> ChatSessionDetail | None:
        with self.database.transaction() as conn:
            row = conn.execute(
                f"SELECT {_SUMMARY_COLUMNS} FROM chat_sessions s "
                "WHERE s.id = %s AND s.owner = %s AND s.deleted_at IS NULL", (session_id, owner)).fetchone()
            if row is None:
                return None
            turns = conn.execute(
                "SELECT seq, question, answer, tool_calls, partial, cost_usd, at FROM chat_turns "
                "WHERE session_id = %s ORDER BY seq", (session_id,)).fetchall()
        return ChatSessionDetail(session=_summary(row), turns=[
            ChatTurn(seq=t[0], question=t[1], answer=t[2], tool_calls=t[3], partial=t[4], cost_usd=t[5], at=t[6])
            for t in turns])

    def delete_session(self, session_id: str, owner: str) -> bool:
        with self.database.transaction() as conn:
            cur = conn.execute("UPDATE chat_sessions SET deleted_at = now() "
                               "WHERE id = %s AND owner = %s AND deleted_at IS NULL", (session_id, owner))
            return cur.rowcount > 0


_memory = MemoryChatHistoryStore()


def memory_store() -> MemoryChatHistoryStore:
    """Store bộ nhớ của process (test đặt lại giữa các test)."""
    return _memory


def chat_history_store_for(settings: Settings) -> ChatHistoryStore:
    """Postgres nếu có `DATABASE_URL`, không thì store bộ nhớ của process."""
    if settings.database_url:
        from src.services.db import get_database

        return PostgresChatHistoryStore(get_database(settings.database_url))
    return _memory


def get_chat_history_store() -> ChatHistoryStore:
    """Dependency FastAPI: store của process theo cấu hình. Test thay bằng `app.dependency_overrides`."""
    return chat_history_store_for(get_settings())
