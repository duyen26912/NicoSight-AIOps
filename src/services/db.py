"""PostgreSQL 16 + pgvector (G3-09).

Pool + repositories incident / proposal / audit (G3-13).

DATABASE_URL trỏ role aiops_runtime: SELECT/INSERT/UPDATE/DELETE trên bảng do aiops_app tạo, không tạo /
sửa bảng, không sửa / xoá audit_log (infra/db/bootstrap.sql). Migration chạy bằng aiops_app.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import contextmanager
from datetime import UTC

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from src.config import Settings
from src.models.audit import GENESIS_HASH, AuditRecord, record_hash
from src.models.incident import Alert, Incident
from src.models.proposal import Proposal
from src.models.rca import RCAResult

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 3
STATE_LOCK = 31301
AUDIT_LOCK = 31302


class Database:
    """One bounded pool per process; transactions are reused by nested services.

    The state lock serializes incident grouping and proposal decisions across
    backend processes. Audit writers also serialize on the tail of the hash chain.
    Policy rejections carry audited=True: commit their blocked audit before raising.
    Other failures roll back the entire state change and its audit.
    """

    def __init__(self, url: str):
        if not url.startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        self.pool = ConnectionPool(
            url,
            min_size=1,
            max_size=10,
            timeout=15,
            kwargs={
                "connect_timeout": CONNECT_TIMEOUT_SECONDS,
                "application_name": "aiops-backend",
                "options": "-c timezone=UTC",
            },
            check=ConnectionPool.check_connection,
            open=True,
        )
        self._local = threading.local()

    @contextmanager
    def transaction(self, lock: int | None = None):
        active = getattr(self._local, "connection", None)
        if active is not None:
            if lock is not None:
                active.execute("SELECT pg_advisory_xact_lock(%s)", (lock,))
            yield active
            return
        rejection = None
        callbacks: list = []
        with self.pool.connection() as conn:
            self._local.connection = conn
            self._local.after_commit = callbacks
            try:
                if lock is not None:
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (lock,))
                try:
                    yield conn
                except Exception as exc:
                    if not getattr(exc, "audited", False):
                        raise
                    rejection = exc
            finally:
                del self._local.connection
                del self._local.after_commit
        # Tới đây là transaction ngoài cùng đã commit (lỗi thì đã ném ra ở trên, callback bị bỏ).
        for fn in callbacks:
            try:
                fn()
            except Exception:
                logger.exception("after_commit callback lỗi")
        if rejection is not None:
            raise rejection

    def after_commit(self, fn) -> None:
        """Chạy `fn` sau khi transaction ngoài cùng của thread commit (G5-01: gửi thông báo); rollback → bỏ.
        Không có transaction đang mở thì chạy ngay."""
        callbacks = getattr(self._local, "after_commit", None)
        if callbacks is None:
            fn()
        else:
            callbacks.append(fn)

    def close(self) -> None:
        self.pool.close()


_databases: dict[str, Database] = {}
_pools_lock = threading.Lock()


def get_database(url: str) -> Database:
    with _pools_lock:
        if url not in _databases:
            _databases[url] = Database(url)
        return _databases[url]


def close_pools() -> None:
    with _pools_lock:
        for database in _databases.values():
            database.close()
        _databases.clear()


class IncidentRepository:
    def __init__(self, database: Database):
        self.database = database

    @contextmanager
    def state(self, service):
        """Reload under a DB lock, then persist only changed model documents.

        No startup-only cache: another worker's updates are visible on every call.
        All alert/incident/RCA/timeline changes in one service operation commit together.
        """
        with self.database.transaction(STATE_LOCK) as conn:
            rows = conn.execute(
                "SELECT id, data, rca, diagnosis_generation, diagnosis_started FROM incidents"
            ).fetchall()
            service._incidents = {r[0]: Incident.model_validate(r[1]) for r in rows}
            service._rca = {r[0]: RCAResult.model_validate(r[2]) for r in rows if r[2] is not None}
            service._diag_gen = {r[0]: r[3] for r in rows}
            service._diag_started = {r[0]: r[4] for r in rows if r[4] is not None}
            alerts = conn.execute("SELECT id, data FROM alerts ORDER BY data->>'received_at', id").fetchall()
            service._alerts = {r[0]: Alert.model_validate(r[1]) for r in alerts}
            service._by_key = {a.key: a.id for a in service._alerts.values()}
            # A resolved alert may have received a later notification than the
            # next firing. Always prefer the currently firing lifecycle.
            service._by_key.update({a.key: a.id for a in service._alerts.values() if a.status == "firing"})
            before_inc = {r[0]: r[1:] for r in rows}
            before_alert = dict(alerts)
            yield
            for inc in service._incidents.values():
                data = inc.model_dump(mode="json")
                rca = service._rca.get(inc.id)
                values = (
                    data,
                    rca.model_dump(mode="json") if rca else None,
                    service._diag_gen.get(inc.id, 0),
                    service._diag_started.get(inc.id),
                )
                if before_inc.get(inc.id) != values:
                    conn.execute(
                        "INSERT INTO incidents (id, data, rca, diagnosis_generation, diagnosis_started) "
                        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET data=excluded.data, "
                        "rca=excluded.rca, diagnosis_generation=excluded.diagnosis_generation, "
                        "diagnosis_started=excluded.diagnosis_started",
                        (inc.id, Jsonb(data), Jsonb(values[1]) if values[1] is not None else None, *values[2:]),
                    )
            for alert in service._alerts.values():
                data = alert.model_dump(mode="json")
                if before_alert.get(alert.id) != data:
                    conn.execute(
                        "INSERT INTO alerts (id, incident_id, source, dedup_key, data) VALUES (%s,%s,%s,%s,%s) "
                        "ON CONFLICT (id) DO UPDATE SET incident_id=excluded.incident_id, data=excluded.data",
                        (alert.id, alert.incident_id, alert.source, alert.dedup_key, Jsonb(data)),
                    )
            for alert_id in before_alert.keys() - service._alerts.keys():
                conn.execute("DELETE FROM alerts WHERE id=%s", (alert_id,))
            for incident_id in before_inc.keys() - service._incidents.keys():
                conn.execute("DELETE FROM incidents WHERE id=%s", (incident_id,))


class ProposalRepository:
    def __init__(self, database: Database):
        self.database = database

    def transaction(self):
        return self.database.transaction(STATE_LOCK)

    def put(self, proposal: Proposal) -> None:
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO proposals (id, incident_id, data) VALUES (%s,%s,%s) "
                "ON CONFLICT (id) DO UPDATE SET data=excluded.data",
                (proposal.id, proposal.incident_id, Jsonb(proposal.model_dump(mode="json"))),
            )

    def get(self, proposal_id: str) -> Proposal | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT data FROM proposals WHERE id=%s", (proposal_id,)).fetchone()
            return Proposal.model_validate(row[0]) if row else None

    def all(self) -> list[Proposal]:
        with self.database.transaction() as conn:
            return [Proposal.model_validate(r[0]) for r in conn.execute("SELECT data FROM proposals").fetchall()]


class AuditRepository:
    def __init__(self, database: Database):
        self.database = database

    def append(self, actor, action, target, outcome, detail, at) -> AuditRecord:
        at = at.astimezone(UTC) if at.tzinfo is not None else at.replace(tzinfo=UTC)
        with self.database.transaction(AUDIT_LOCK) as conn:
            last = conn.execute("SELECT id, hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            prev = last[1] if last else GENESIS_HASH
            record = AuditRecord(
                id=last[0] + 1 if last else 1,
                at=at,
                actor=actor,
                action=action,
                target=target,
                outcome=outcome,
                detail=detail,
                prev_hash=prev,
                hash=GENESIS_HASH,
            )
            record = record.model_copy(update={"hash": record_hash(prev, record.model_dump(mode="json"))})
            conn.execute(
                "INSERT INTO audit_log (id, at, actor, action, target, outcome, detail, prev_hash, hash) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (record.id, record.at, actor, action, target, outcome, Jsonb(detail), prev, record.hash),
            )
            return record

    def records(self, limit: int | None = None) -> list[AuditRecord]:
        with self.database.transaction() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                if limit is None:
                    cur.execute("SELECT * FROM audit_log ORDER BY id")
                else:
                    cur.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT %s", (max(0, limit),))
                return [AuditRecord.model_validate(row) for row in cur.fetchall()]

    def __len__(self) -> int:
        with self.database.transaction() as conn:
            return conn.execute("SELECT count(*) FROM audit_log").fetchone()[0]


def is_configured(settings: Settings) -> bool:
    return settings.database_url.startswith(("postgresql://", "postgres://"))


async def check(settings: Settings) -> dict:
    # The synchronous driver in a worker also supports Windows Proactor loops.
    return await asyncio.to_thread(_check, settings)


def _check(settings: Settings) -> dict:
    """Thử kết nối DB, trả trạng thái cho /health.

    Không ném lỗi và không trả chuỗi lỗi chi tiết (/health không cần đăng nhập): chỉ tên lớp lỗi; chi tiết
    ghi vào log.
    """
    if not is_configured(settings):
        return {"configured": False}
    try:
        with psycopg.connect(
            settings.database_url, connect_timeout=CONNECT_TIMEOUT_SECONDS, application_name="aiops-backend-health"
        ) as conn:
            cur = conn.execute(
                "select current_user, current_setting('server_version'),"
                " (select extversion from pg_extension where extname = 'vector')"
            )
            user, server_version, vector = cur.fetchone()
    except Exception as exc:  # noqa: BLE001 — /health phải luôn trả lời
        logger.warning("DB: không kết nối được: %s", exc)
        return {"configured": True, "ok": False, "error": type(exc).__name__}
    return {"configured": True, "ok": True, "user": user, "server_version": server_version, "vector": vector}
