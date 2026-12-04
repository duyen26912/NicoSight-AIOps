"""Sổ chi phí LLM (G5-02, PRD E.9): ghi mỗi lượt gọi model thật, tổng hợp cho `GET /finops/summary`.

Ghi ở MỘT chỗ cho mỗi loại lời gọi, không rải ở từng node:
- `llm_client.openai_chat` (chat completion: investigator RCA single / react, trợ lý AI chat);
- `vector_store.OpenAIEmbedder.embed` (embedding: tìm runbook / thẻ Train, nạp tri thức, lý do từ chối).
Hàm giả trong test / bench mock không đi qua hai chỗ này nên không ghi.

Ngữ cảnh (thành phần, incident, session, người hỏi) không truyền qua tham số mà qua `usage_scope(...)` (contextvar):
pipeline chẩn đoán mở scope `rca` trong thread của nó, route `/chat` mở scope `chat`, script nạp tri thức mở `ingest`.
Ngoài mọi scope → `other`. `asyncio.to_thread` và task con copy contextvar nên tool chạy trong thread vẫn đúng scope.

Ghi sổ KHÔNG BAO GIỜ làm hỏng lời gọi LLM: lỗi DB chỉ log warning và tăng `unrecorded_events()`.
Không có Postgres (máy dev, CI) → sổ trong bộ nhớ của process (giới hạn `MEMORY_MAX_EVENTS` dòng).

Đọc: `summary(days)` cho `GET /finops/summary`; `chat_cost_today(username)` cho trần chi phí chat theo ngày (G5-15,
`src/api/chat_budget.py`).
"""

from __future__ import annotations

import asyncio
import logging
import math
import threading
import time
from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Protocol

from src.config import Settings, get_settings
from src.models.finops import (
    MAX_DAYS,
    BudgetStatus,
    DayUsage,
    Distribution,
    FinOpsSummary,
    IncidentCost,
    UsageGroup,
    UsageKind,
    UsageTotals,
    UserChatCost,
)

if TYPE_CHECKING:
    from src.agents.llm_client import LLMReply
    from src.services.db import Database

logger = logging.getLogger("itops.llm_usage")

MEMORY_MAX_EVENTS = 20_000
TOP_INCIDENTS = 10


@dataclass(frozen=True)
class UsageScope:
    component: str = "other"
    incident_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    username: str | None = None


@dataclass(frozen=True)
class UsageEvent:
    kind: UsageKind
    model: str
    ok: bool
    component: str = "other"
    at: datetime = field(default_factory=lambda: datetime.now(UTC))
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int | None = None
    error: str | None = None
    incident_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    username: str | None = None


_SCOPE: ContextVar[UsageScope | None] = ContextVar("llm_usage_scope", default=None)


@contextmanager
def usage_scope(component: str, **fields: str | None) -> Iterator[UsageScope]:
    """Gắn ngữ cảnh cho mọi lượt gọi model bên trong khối (kể cả thread / task con tạo ra trong khối)."""
    scope = UsageScope(component=component, **fields)
    token = _SCOPE.set(scope)
    try:
        yield scope
    finally:
        _SCOPE.reset(token)


def current_scope() -> UsageScope:
    return _SCOPE.get() or UsageScope()


# ------------------------------------------------------------------ ledger


class UsageLedger(Protocol):
    storage: str

    def add(self, event: UsageEvent) -> None: ...

    def events(self, start: datetime, end: datetime) -> list[UsageEvent]: ...

    def chat_cost(self, username: str, start: datetime, end: datetime) -> float: ...


class MemoryLedger:
    """Sổ trong bộ nhớ: máy dev / CI không có Postgres. Mất khi restart."""

    storage = "memory"

    def __init__(self, max_events: int = MEMORY_MAX_EVENTS):
        self._events: deque[UsageEvent] = deque(maxlen=max_events)
        self._lock = threading.Lock()

    def add(self, event: UsageEvent) -> None:
        with self._lock:
            self._events.append(event)

    def events(self, start: datetime, end: datetime) -> list[UsageEvent]:
        with self._lock:
            return [e for e in self._events if start <= e.at < end]

    def chat_cost(self, username: str, start: datetime, end: datetime) -> float:
        with self._lock:
            return sum(e.cost_usd for e in self._events
                       if e.component == "chat" and e.username == username and start <= e.at < end)


_COLUMNS = ("at", "kind", "component", "model", "input_tokens", "cached_input_tokens", "output_tokens", "cost_usd",
            "latency_ms", "ok", "error", "incident_id", "session_id", "request_id", "username")


class PostgresLedger:
    """Bảng `llm_usage` (migration 007). `aiops_runtime` chỉ INSERT / SELECT."""

    storage = "postgres"

    def __init__(self, database: Database):
        self.database = database

    def add(self, event: UsageEvent) -> None:
        values = tuple(getattr(event, c) for c in _COLUMNS)
        with self.database.transaction() as conn:
            conn.execute(
                f"INSERT INTO llm_usage ({', '.join(_COLUMNS)}) VALUES ({', '.join(['%s'] * len(_COLUMNS))})", values
            )

    def events(self, start: datetime, end: datetime) -> list[UsageEvent]:
        with self.database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {', '.join(_COLUMNS)} FROM llm_usage WHERE at >= %s AND at < %s ORDER BY at, id", (start, end)
            ).fetchall()
        return [UsageEvent(**dict(zip(_COLUMNS, r, strict=True))) for r in rows]

    def chat_cost(self, username: str, start: datetime, end: datetime) -> float:
        """Một SUM trên index `llm_usage_chat_user_at` (migration 007), không kéo từng dòng về."""
        with self.database.transaction() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage "
                "WHERE component = 'chat' AND username = %s AND at >= %s AND at < %s", (username, start, end)
            ).fetchone()
        return float(row[0]) if row else 0.0


_memory = MemoryLedger()
_override: UsageLedger | None = None
_unrecorded = 0
_unrecorded_lock = threading.Lock()


def get_usage_ledger(settings: Settings | None = None) -> UsageLedger:
    """Postgres nếu có `DATABASE_URL`, không thì sổ bộ nhớ của process. Test thay bằng `use_ledger(...)`."""
    if _override is not None:
        return _override
    s = settings or get_settings()
    if s.database_url:
        from src.services.db import get_database

        return PostgresLedger(get_database(s.database_url))
    return _memory


@contextmanager
def use_ledger(ledger: UsageLedger) -> Iterator[UsageLedger]:
    """Test: thay sổ của process trong khối."""
    global _override
    previous, _override = _override, ledger
    try:
        yield ledger
    finally:
        _override = previous


def unrecorded_events() -> int:
    return _unrecorded


def record(event: UsageEvent) -> None:
    """Ghi một lượt gọi, điền ngữ cảnh từ scope hiện tại. Không ném lỗi."""
    global _unrecorded
    scope = current_scope()
    event = replace(event, component=scope.component, incident_id=scope.incident_id, session_id=scope.session_id,
                    request_id=scope.request_id, username=scope.username)
    try:
        get_usage_ledger().add(event)
    except Exception as exc:  # sổ chi phí không được làm hỏng chẩn đoán / chat
        with _unrecorded_lock:
            _unrecorded += 1
        logger.warning("Không ghi được llm_usage (%s): %s", type(exc).__name__, exc)


async def arecord(event: UsageEvent) -> None:
    """Như `record`, chạy trong thread để không chặn event loop bằng I/O của Postgres."""
    await asyncio.to_thread(record, event)


def llm_event(reply: LLMReply, *, latency_ms: int | None) -> UsageEvent:
    return UsageEvent(
        kind="llm", model=reply.model or "unknown", ok=True, input_tokens=reply.input_tokens,
        cached_input_tokens=reply.cached_input_tokens, output_tokens=reply.output_tokens, cost_usd=reply.cost_usd,
        latency_ms=latency_ms,
    )


def error_event(kind: UsageKind, model: str, exc: BaseException, *, latency_ms: int | None) -> UsageEvent:
    return UsageEvent(kind=kind, model=model or "unknown", ok=False, error=type(exc).__name__, latency_ms=latency_ms)


def elapsed_ms(t0: float) -> int:
    return max(0, round((time.monotonic() - t0) * 1000))


# ------------------------------------------------------------------ tổng hợp


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank: phần tử thứ ceil(q·n) của dãy đã sắp. Dãy rỗng → 0."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))
    return ordered[idx]


def distribution(values: list[float], ndigits: int = 6) -> Distribution:
    if not values:
        return Distribution()
    return Distribution(count=len(values), p50=round(percentile(values, 0.5), ndigits),
                        p90=round(percentile(values, 0.9), ndigits), max=round(max(values), ndigits))


def _totals(events: Iterable[UsageEvent]) -> dict:
    out = {"cost_usd": 0.0, "calls": 0, "failed_calls": 0, "input_tokens": 0, "cached_input_tokens": 0,
           "output_tokens": 0}
    for e in events:
        out["cost_usd"] += e.cost_usd
        out["calls"] += 1
        out["failed_calls"] += 0 if e.ok else 1
        out["input_tokens"] += e.input_tokens
        out["cached_input_tokens"] += e.cached_input_tokens
        out["output_tokens"] += e.output_tokens
    out["cost_usd"] = round(out["cost_usd"], 6)
    return out


def _groups(events: list[UsageEvent], key) -> list[UsageGroup]:
    buckets: dict[str, list[UsageEvent]] = {}
    for e in events:
        buckets.setdefault(key(e), []).append(e)
    groups = [UsageGroup(key=k, **_totals(v)) for k, v in buckets.items()]
    return sorted(groups, key=lambda g: (-g.cost_usd, g.key))


def window(now: datetime, days: int, offset_hours: int) -> tuple[datetime, datetime, timezone]:
    """[0 giờ địa phương của (hôm nay − days + 1), now]."""
    tz = timezone(timedelta(hours=offset_hours))
    local_today = now.astimezone(tz).date()
    first = local_today - timedelta(days=days - 1)
    start = datetime(first.year, first.month, first.day, tzinfo=tz)
    return start, now, tz


def chat_cost_today(username: str, *, now: datetime | None = None, settings: Settings | None = None,
                    ledger: UsageLedger | None = None) -> tuple[float, datetime]:
    """Chi phí chat của `username` từ 0 giờ địa phương hôm nay tới `now` (G5-15) và mốc 0 giờ hôm sau (lúc trần mở lại).

    Chỉ component `chat`: RCA / embedding nạp tri thức / `other` không tính (RCA có trần riêng mỗi incident)."""
    s = settings or get_settings()
    now = now or datetime.now(UTC)
    start, _, _ = window(now, 1, s.finops_utc_offset_hours)
    cost = (ledger or get_usage_ledger(s)).chat_cost(username, start, now + timedelta(microseconds=1))
    return round(cost, 6), start + timedelta(days=1)


def summarize(events: list[UsageEvent], *, now: datetime, days: int, settings: Settings, storage: str) -> FinOpsSummary:
    """Gom các lượt gọi trong khoảng thành `FinOpsSummary` (hàm thuần, test không cần DB)."""
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days phải trong 1–{MAX_DAYS}")
    start, end, tz = window(now, days, settings.finops_utc_offset_hours)
    events = [e for e in events if start <= e.at <= end]

    def local_day(e: UsageEvent) -> date:
        return e.at.astimezone(tz).date()

    by_day: dict[date, DayUsage] = {}
    for i in range(days):
        d = start.date() + timedelta(days=i)
        by_day[d] = DayUsage(date=d)
    for e in events:
        day = by_day[local_day(e)]
        day.cost_usd += e.cost_usd
        day.calls += 1
        day.by_component[e.component] = day.by_component.get(e.component, 0.0) + e.cost_usd
    for day in by_day.values():
        day.cost_usd = round(day.cost_usd, 6)
        day.by_component = {k: round(v, 6) for k, v in sorted(day.by_component.items())}

    rca = [e for e in events if e.component == "rca" and e.incident_id]
    per_incident: dict[str, list[UsageEvent]] = {}
    for e in rca:
        per_incident.setdefault(e.incident_id, []).append(e)
    incidents = [
        IncidentCost(incident_id=k, cost_usd=round(sum(e.cost_usd for e in v), 6), calls=len(v),
                     runs=len({e.request_id for e in v}), last_at=max(e.at for e in v))
        for k, v in per_incident.items()
    ]
    incidents.sort(key=lambda c: (-c.cost_usd, c.incident_id))

    chat = [e for e in events if e.component == "chat"]
    per_user: dict[str, list[UsageEvent]] = {}
    per_question: dict[str, float] = {}
    for e in chat:
        per_user.setdefault(e.username or "(không rõ)", []).append(e)
        if e.request_id:
            per_question[e.request_id] = per_question.get(e.request_id, 0.0) + e.cost_usd
    users = [
        UserChatCost(username=u, cost_usd=round(sum(e.cost_usd for e in v), 6),
                     questions=len({e.request_id for e in v if e.request_id}), calls=len(v))
        for u, v in per_user.items()
    ]
    users.sort(key=lambda u: (-u.cost_usd, u.username))

    budget = settings.llm_daily_budget_usd
    today = by_day[now.astimezone(tz).date()].cost_usd
    latencies = [float(e.latency_ms) for e in events if e.kind == "llm" and e.ok and e.latency_ms is not None]
    return FinOpsSummary(
        generated_at=now,
        start=start,
        end=end,
        days=days,
        utc_offset_hours=settings.finops_utc_offset_hours,
        storage=storage,
        totals=UsageTotals(**_totals(events)),
        budget=BudgetStatus(daily_budget_usd=budget, today_cost_usd=today,
                            today_ratio=round(today / budget, 4) if budget > 0 else None,
                            over_budget=budget > 0 and today > budget),
        by_day=list(by_day.values()),
        by_component=_groups(events, lambda e: e.component),
        by_kind=_groups(events, lambda e: e.kind),
        by_model=_groups(events, lambda e: e.model),
        top_incidents=incidents[:TOP_INCIDENTS],
        chat_by_user=users,
        per_incident_usd=distribution([c.cost_usd for c in incidents]),
        per_chat_question_usd=distribution(list(per_question.values())),
        llm_latency_ms=distribution(latencies, ndigits=1),
        unrecorded_events=unrecorded_events(),
    )


def summary(days: int = 7, *, now: datetime | None = None, settings: Settings | None = None,
            ledger: UsageLedger | None = None) -> FinOpsSummary:
    s = settings or get_settings()
    ledger = ledger or get_usage_ledger(s)
    now = now or datetime.now(UTC)
    start, end, _ = window(now, days, s.finops_utc_offset_hours)
    return summarize(ledger.events(start, end + timedelta(microseconds=1)), now=now, days=days, settings=s,
                     storage=ledger.storage)
