"""Sổ các bước chẩn đoán (G5-30, PRD E.10): nguồn cho tab "Quá trình chẩn đoán" (`GET /incidents/{id}/trace`).

Ghi ở MỘT chỗ: `tracing.observe()` (mọi bước của graph / ReAct / RAG / propose đã là span Langfuse) và
`tracing.traced_chat()` (mỗi lời gọi LLM) gọi `begin()` / `StepHandle.update()` / `StepHandle.end()` ở đây. Không rải
lệnh ghi ở từng node. Bước chỉ được ghi trong `run_scope(incident_id, generation)`, do pipeline live mở quanh một lần
chẩn đoán; ngoài scope (bench / replay / chat / test không mở scope) mọi hàm là no-op → hành vi agent không đổi.
Chạy cả khi tắt Langfuse.

- Ngữ cảnh qua contextvar (như `llm_usage.usage_scope`): `asyncio.to_thread` và task con copy contextvar, nên bước
  chạy trong thread (collect, tool) vẫn đúng lần chẩn đoán và đúng bước cha.
- Bước đã xong được đưa vào hàng đợi, một thread nền ghi vào sổ (Postgres `agent_steps`, migration 011; không có
  Postgres thì sổ bộ nhớ) rồi phát sự kiện WS `diagnosis.step`. Bắt đầu bước cũng phát sự kiện (status `running`).
  Ghi sổ / phát sự kiện KHÔNG BAO GIỜ làm hỏng hay chặn chẩn đoán: lỗi chỉ log warning + tăng `unrecorded_steps()`.
- Bước đang chạy nằm trong bộ nhớ của tiến trình (backend chạy 1 worker, `replicas: 1`): API ghép vào khi đọc.
- input / output / metadata qua `tracing.redact()` rồi cắt còn ≤ `MAX_FIELD_CHARS` ký tự JSON. Lời gọi LLM không
  lưu messages gửi đi (chỉ số lượng), chỉ lưu câu trả lời (thought / tool call / kết luận) + model, token, cost.
"""

from __future__ import annotations

import itertools
import json
import logging
import queue
import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol

from src.config import Settings, get_settings
from src.models.agent_trace import AgentStep, AgentTrace, StepStage

if TYPE_CHECKING:
    from src.services.db import Database

logger = logging.getLogger("itops.agent_trace")

MAX_FIELD_CHARS = 4000
MEMORY_MAX_INCIDENTS = 200
FLUSH_TIMEOUT_S = 5.0

_EVIDENCE = {"topology", "ranking", "collect"}
_RAG = {"rag", "search_knowledge", "recall_live_memory"}
_INVESTIGATE = {"investigate", "checklist", "llm"}


def stage_of(name: str) -> StepStage:
    """Tầng của pipeline theo tên span (giữ đúng tên span Langfuse, G3-14)."""
    if name in ("incident", "diagnose"):
        return "pipeline"
    if name in _EVIDENCE:
        return "evidence"
    if name in _RAG:
        return "rag"
    if name in _INVESTIGATE or name.startswith(("iteration-", "attempt-", "tool:")):
        return "investigate"
    if name == "grounding":
        return "verify"
    if name == "propose":
        return "propose"
    return "other"


TOOL_CONTENT_CHARS = 1500  # phần đầu nội dung tool (đúng chữ LLM đọc) lưu vào output của bước `tool:*` (G6-17)


def clip(text: str, limit: int) -> str:
    """Cắt chuỗi và nói rõ là đã cắt (G6-17: trước đây cắt im lặng bằng "…", UI không biết còn bao nhiêu)."""
    if len(text) <= limit:
        return text
    return f"{text[:limit]}… (cắt, còn {len(text) - limit} ký tự)"


def compact(value: Any, limit: int = MAX_FIELD_CHARS) -> Any:
    """Redact + đưa về kiểu JSON + cắt ngắn. Chuỗi dài: cắt kèm "… (cắt, còn N ký tự)"; object dài:
    `{"_truncated", "chars", "preview"}`."""
    from src.services.tracing import redact  # import muộn: tracing import module này

    if value is None:
        return None
    value = redact(value)
    if isinstance(value, str):
        return clip(value, limit)
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = json.dumps(str(value), ensure_ascii=False)
    if len(text) <= limit:
        return json.loads(text)
    return {"_truncated": True, "chars": len(text), "preview": text[:limit] + "…"}


# ------------------------------------------------------------------ bước


@dataclass
class StepRecord:
    incident_id: str
    generation: int
    seq: int
    parent_seq: int | None
    name: str
    kind: str
    started_at: datetime
    input: Any = None
    metadata: dict[str, Any] | None = None
    output: Any = None
    status: str = "running"
    status_message: str | None = None
    ended_at: datetime | None = None
    model: str | None = None
    tokens: int = 0
    cost_usd: float = 0.0

    def to_step(self) -> AgentStep:
        duration = None
        if self.ended_at is not None:
            duration = max(0, round((self.ended_at - self.started_at).total_seconds() * 1000))
        return AgentStep(
            seq=self.seq, parent_seq=self.parent_seq, name=self.name, kind=self.kind, stage=stage_of(self.name),
            status=self.status, status_message=self.status_message, started_at=self.started_at,
            ended_at=self.ended_at, duration_ms=duration, input=self.input, metadata=self.metadata,
            output=self.output, model=self.model, tokens=self.tokens, cost_usd=self.cost_usd,
        )


@dataclass
class _Run:
    incident_id: str
    generation: int
    counter: Iterator[int] = field(default_factory=lambda: itertools.count(1))
    lock: threading.Lock = field(default_factory=threading.Lock)
    open: dict[int, StepRecord] = field(default_factory=dict)

    def next_seq(self) -> int:
        with self.lock:
            return next(self.counter)


_RUN: ContextVar[_Run | None] = ContextVar("agent_trace_run", default=None)
_PARENT: ContextVar[int | None] = ContextVar("agent_trace_parent", default=None)
_active: dict[str, _Run] = {}  # incident_id → lần chẩn đoán đang chạy trong tiến trình này
_active_lock = threading.Lock()


def active() -> bool:
    """Đang trong `run_scope` (có ghi bước)."""
    return _RUN.get() is not None


_LEVEL_STATUS = {"WARNING": "warning", "ERROR": "error"}


class StepHandle:
    """Một bước đang mở. `update()` nhận đúng các trường của `Observation.update` (Langfuse) để `tracing` chuyển
    tiếp nguyên vẹn; trường không dùng bị bỏ qua. Không bao giờ ném lỗi."""

    __slots__ = ("_rec", "_run", "_token", "_closed")

    def __init__(self, rec: StepRecord, run: _Run, token: Token):
        self._rec, self._run, self._token, self._closed = rec, run, token, False

    def update(self, **fields: Any) -> None:
        try:
            rec = self._rec
            if "output" in fields:
                rec.output = compact(fields["output"])
            if "metadata" in fields and isinstance(fields["metadata"], dict):
                rec.metadata = compact({**(rec.metadata or {}), **fields["metadata"]})
            if (level := fields.get("level")) is not None:
                rec.status = _LEVEL_STATUS.get(str(level), "ok")
            if (msg := fields.get("status_message")) is not None:
                rec.status_message = str(msg)[:500]
            if fields.get("model"):
                rec.model = str(fields["model"])[:100]
            usage = fields.get("usage_details")
            if isinstance(usage, dict):
                rec.tokens = sum(int(v) for v in usage.values() if isinstance(v, int | float) and v > 0)
            cost = fields.get("cost_details")
            if isinstance(cost, dict) and isinstance(cost.get("total"), int | float):
                rec.cost_usd = max(0.0, float(cost["total"]))
        except Exception as e:  # noqa: BLE001 - ghi bước không được làm hỏng chẩn đoán
            logger.warning("agent_trace update %s lỗi: %s", self._rec.name, e)

    def end(self, exc: BaseException | None = None) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            _PARENT.reset(self._token)
        except ValueError:  # đóng ở context khác (không xảy ra với `observe`): bỏ qua, chỉ ảnh hưởng bước cha
            pass
        try:
            rec = self._rec
            rec.ended_at = datetime.now(UTC)
            if exc is not None:
                rec.status = "error"
                rec.status_message = error_message(exc, rec)[:500]
            elif rec.status == "running":
                rec.status = "ok"
            with self._run.lock:
                self._run.open.pop(rec.seq, None)
            _writer().put(rec)
        except Exception as e:  # noqa: BLE001
            logger.warning("agent_trace end %s lỗi: %s", self._rec.name, e)


def error_message(exc: BaseException, rec: StepRecord) -> str:
    """Thông báo lỗi của bước, kèm ngữ cảnh khi exception rỗng (G6-17: UI từng hiện "TimeoutError: " trống trơn).

    Timeout của chẩn đoán là `asyncio.wait_for` quanh bước `investigate` (metadata `timeout_s`): bước đó nhận
    `TimeoutError`, các bước con đang chạy nhận `CancelledError`."""
    import asyncio

    text = str(exc).strip()
    if text:
        return f"{type(exc).__name__}: {text}"
    elapsed = (datetime.now(UTC) - rec.started_at).total_seconds()
    limit = (rec.metadata or {}).get("timeout_s")
    if isinstance(exc, TimeoutError):
        cap = f" (ngưỡng timeout_s = {limit:g} s)" if isinstance(limit, int | float) else ""
        return f"Quá thời gian ở bước {rec.name} sau {elapsed:.1f} s{cap}; các bước sau không chạy"
    if isinstance(exc, asyncio.CancelledError):
        return (f"Bị huỷ ở bước {rec.name} sau {elapsed:.1f} s (bước bao ngoài quá thời gian hoặc chẩn đoán bị "
                "dừng)")
    return f"{type(exc).__name__} ở bước {rec.name} sau {elapsed:.1f} s (không có thông báo lỗi)"


def begin(name: str, *, as_type: str = "span", fields: dict[str, Any] | None = None) -> StepHandle | None:
    """Mở bước con của bước đang mở. Ngoài `run_scope` → None. Gọi `end()` đúng một lần, ở cùng context."""
    run = _RUN.get()
    if run is None:
        return None
    try:
        fields = fields or {}
        raw_input = fields.get("input")
        if as_type == "generation" and isinstance(raw_input, list):
            raw_input = {"messages": len(raw_input)}  # không lưu prompt / ngữ cảnh gửi LLM
        meta = fields.get("metadata")
        rec = StepRecord(
            incident_id=run.incident_id, generation=run.generation, seq=run.next_seq(), parent_seq=_PARENT.get(),
            name=name[:200], kind=as_type, started_at=datetime.now(UTC), input=compact(raw_input),
            metadata=compact(meta) if isinstance(meta, dict) else None,
            model=str(fields["model"])[:100] if fields.get("model") else None,
        )
        with run.lock:
            run.open[rec.seq] = rec
        token = _PARENT.set(rec.seq)
        _writer().put_started(rec)
        return StepHandle(rec, run, token)
    except Exception as e:  # noqa: BLE001
        logger.warning("agent_trace begin %s lỗi: %s", name, e)
        return None


@contextmanager
def run_scope(incident_id: str, generation: int) -> Iterator[None]:
    """Ghi mọi bước bên trong khối là lần chẩn đoán `generation` của incident. Thoát khối: chờ sổ ghi xong (có hạn)
    để API đọc thấy đủ bước ngay khi incident rời `diagnosing`."""
    run = _Run(incident_id=incident_id, generation=generation)
    with _active_lock:
        _active[incident_id] = run
    token, parent = _RUN.set(run), _PARENT.set(None)
    try:
        yield
    finally:
        _RUN.reset(token)
        _PARENT.reset(parent)
        with _active_lock:
            if _active.get(incident_id) is run:
                del _active[incident_id]
        _writer().flush(FLUSH_TIMEOUT_S)


# ------------------------------------------------------------------ sổ


class StepLedger(Protocol):
    storage: str

    def add(self, rec: StepRecord) -> None: ...

    def steps(self, incident_id: str) -> list[StepRecord]: ...


class MemoryStepLedger:
    """Sổ trong bộ nhớ (máy dev / CI không có Postgres): giữ `max_incidents` incident gần nhất, mất khi restart."""

    storage = "memory"

    def __init__(self, max_incidents: int = MEMORY_MAX_INCIDENTS):
        self._rows: OrderedDict[str, list[StepRecord]] = OrderedDict()
        self._max = max_incidents
        self._lock = threading.Lock()

    def add(self, rec: StepRecord) -> None:
        with self._lock:
            rows = self._rows.setdefault(rec.incident_id, [])
            if any((r.generation, r.seq) == (rec.generation, rec.seq) for r in rows):
                return  # như ON CONFLICT DO NOTHING
            rows.append(rec)
            self._rows.move_to_end(rec.incident_id)
            while len(self._rows) > self._max:
                self._rows.popitem(last=False)

    def steps(self, incident_id: str) -> list[StepRecord]:
        with self._lock:
            return list(self._rows.get(incident_id, []))


_COLUMNS = ("incident_id", "generation", "seq", "parent_seq", "name", "kind", "stage", "status", "status_message",
            "started_at", "ended_at", "input", "metadata", "output", "model", "tokens", "cost_usd")
_JSON_COLUMNS = {"input", "metadata", "output"}


class PostgresStepLedger:
    """Bảng `agent_steps` (migration 011). `aiops_runtime` chỉ INSERT / SELECT."""

    storage = "postgres"

    def __init__(self, database: Database):
        self.database = database

    def add(self, rec: StepRecord) -> None:
        from psycopg.types.json import Jsonb

        row = {**rec.__dict__, "stage": stage_of(rec.name)}
        values = tuple(Jsonb(row[c]) if c in _JSON_COLUMNS and row[c] is not None else row[c] for c in _COLUMNS)
        with self.database.transaction() as conn:
            conn.execute(
                f"INSERT INTO agent_steps ({', '.join(_COLUMNS)}) VALUES ({', '.join(['%s'] * len(_COLUMNS))}) "
                "ON CONFLICT (incident_id, generation, seq) DO NOTHING",
                values,
            )

    def steps(self, incident_id: str) -> list[StepRecord]:
        cols = [c for c in _COLUMNS if c != "stage"]
        with self.database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {', '.join(cols)} FROM agent_steps WHERE incident_id = %s ORDER BY generation, seq",
                (incident_id,),
            ).fetchall()
        return [StepRecord(**dict(zip(cols, r, strict=True))) for r in rows]


_memory = MemoryStepLedger()
_override: StepLedger | None = None
_unrecorded = 0
_unrecorded_lock = threading.Lock()


def get_step_ledger(settings: Settings | None = None) -> StepLedger:
    """Postgres nếu có `DATABASE_URL`, không thì sổ bộ nhớ. Test thay bằng `use_ledger(...)`."""
    if _override is not None:
        return _override
    s = settings or get_settings()
    if s.database_url:
        from src.services.db import get_database

        return PostgresStepLedger(get_database(s.database_url))
    return _memory


@contextmanager
def use_ledger(ledger: StepLedger) -> Iterator[StepLedger]:
    """Test: thay sổ của tiến trình trong khối."""
    global _override
    previous, _override = _override, ledger
    try:
        yield ledger
    finally:
        _override = previous


def unrecorded_steps() -> int:
    return _unrecorded


# ------------------------------------------------------------------ thread ghi


class _Writer:
    """Một thread daemon: ghi bước đã xong vào sổ và phát sự kiện, theo đúng thứ tự đưa vào."""

    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="agent-trace", daemon=True)
        self._thread.start()

    def put(self, rec: StepRecord) -> None:
        self._queue.put(("done", rec))

    def put_started(self, rec: StepRecord) -> None:
        # Chụp lại ngay: bản ghi còn bị sửa (output / status) trước khi thread xử lý tới.
        self._queue.put(("started", _event_fields(rec)))

    def flush(self, timeout: float) -> bool:
        done = threading.Event()
        self._queue.put(("flush", done))
        return done.wait(timeout)

    def _loop(self) -> None:
        while True:
            kind, item = self._queue.get()
            try:
                if kind == "flush":
                    item.set()
                elif kind == "done":
                    _store(item)
                else:
                    _notify(item, getattr(get_step_ledger(), "database", None))
            except Exception as e:  # noqa: BLE001 - thread phải sống
                logger.warning("agent_trace writer lỗi: %s", e)


def _store(rec: StepRecord) -> None:
    global _unrecorded
    try:
        ledger = get_step_ledger()
        ledger.add(rec)
    except Exception as exc:  # noqa: BLE001 - sổ bước không được làm hỏng chẩn đoán
        with _unrecorded_lock:
            _unrecorded += 1
        logger.warning("Không ghi được agent_steps (%s): %s", type(exc).__name__, exc)
        return
    _notify(_event_fields(rec), getattr(ledger, "database", None))


def _event_fields(rec: StepRecord) -> dict[str, Any]:
    return {"incident_id": rec.incident_id, "generation": rec.generation, "seq": rec.seq, "name": rec.name,
            "status": rec.status}


def _notify(fields: dict[str, Any], database: Database | None) -> None:
    from src.services import events

    extra = dict(fields)
    incident_id = extra.pop("incident_id")
    try:
        events.publish("diagnosis.step", incident_id, database=database, extra=extra)
    except Exception as exc:  # noqa: BLE001 - sự kiện chỉ là gợi ý tải lại
        logger.warning("Không phát được diagnosis.step (%s): %s", type(exc).__name__, exc)


_writer_instance: _Writer | None = None
_writer_lock = threading.Lock()


def _writer() -> _Writer:
    global _writer_instance
    if _writer_instance is None:
        with _writer_lock:
            if _writer_instance is None:
                _writer_instance = _Writer()
    return _writer_instance


def flush(timeout: float = FLUSH_TIMEOUT_S) -> bool:
    """Chờ thread ghi xử lý hết hàng đợi hiện có (test, tắt app)."""
    return _writer().flush(timeout)


# ------------------------------------------------------------------ đọc


def get_trace(incident_id: str, generation: int | None = None, *, trace_url: str | None = None,
              ledger: StepLedger | None = None) -> AgentTrace:
    """Quá trình của một lần chẩn đoán (mặc định: lần mới nhất). Ghép bước đang chạy nếu lần đó đang chạy ở đây."""
    ledger = ledger or get_step_ledger()
    rows = ledger.steps(incident_id)
    with _active_lock:
        run = _active.get(incident_id)
    running: list[StepRecord] = []
    if run is not None:
        with run.lock:
            running = list(run.open.values())
    gens = sorted({r.generation for r in rows} | ({run.generation} if run is not None else set()))
    if not gens:
        return AgentTrace(incident_id=incident_id, status="empty", storage=ledger.storage)
    gen = generation if generation is not None else gens[-1]
    is_running = run is not None and run.generation == gen
    done = {r.seq: r for r in rows if r.generation == gen}
    if is_running:
        for r in running:
            done.setdefault(r.seq, r)
    steps = [r.to_step() for r in sorted(done.values(), key=lambda r: r.seq)]
    llm = [s for s in steps if s.kind == "generation"]
    started = min((s.started_at for s in steps), default=None)
    finished = None if is_running else max((s.ended_at for s in steps if s.ended_at), default=None)
    status = "running" if is_running else ("done" if steps else "empty")
    return AgentTrace(
        incident_id=incident_id,
        generation=gen if (steps or is_running) else None,
        generations=gens,
        status=status,
        started_at=started,
        finished_at=finished,
        duration_ms=(max(0, round((finished - started).total_seconds() * 1000)) if started and finished else None),
        cost_usd=round(sum(s.cost_usd for s in llm), 6),
        embedding_cost_usd=_embedding_cost(steps),
        budget_usd=_budget(steps),
        tokens=sum(s.tokens for s in llm),
        llm_calls=len(llm),
        tool_calls=sum(1 for s in steps if s.name.startswith("tool:")),
        trace_url=trace_url if gen == gens[-1] else None,
        storage=ledger.storage,
        steps=steps,
    )


def _embedding_cost(steps: list[AgentStep]) -> float:
    """Chi phí embedding của các lần tra RAG (G6-17): mỗi bước `search_knowledge` ghi `cost_usd` của lần tra đó; đây
    cũng là phần `ctx.retrievals.cost_usd` mà chẩn đoán cộng vào `rca.cost_usd`."""
    total = 0.0
    for s in steps:
        out = s.output if isinstance(s.output, dict) else {}
        if s.name == "search_knowledge" and isinstance(out.get("cost_usd"), int | float):
            total += max(0.0, float(out["cost_usd"]))
    return round(total, 8)


def _budget(steps: list[AgentStep]) -> float | None:
    """Trần chi phí / incident mà Verifier đã áp (output `budget_usd` của bước `grounding`); None khi chưa tới Verifier."""
    for s in reversed(steps):
        out = s.output if isinstance(s.output, dict) else {}
        if s.name == "grounding" and isinstance(out.get("budget_usd"), int | float):
            return float(out["budget_usd"])
    return None
