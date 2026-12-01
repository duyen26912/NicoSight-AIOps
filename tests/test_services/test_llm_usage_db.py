"""G5-02: sổ `llm_usage` trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Ghi / đọc lại đủ cột, tổng hợp từ DB giống từ bộ nhớ, backend (aiops_runtime) không sửa / xoá được dòng đã ghi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import errors

from src.config import Settings
from src.services import llm_usage
from src.services.llm_usage import PostgresLedger, UsageEvent, usage_scope, use_ledger


def test_roundtrip_and_summary(persistence_db):
    ledger = PostgresLedger(persistence_db)
    now = datetime.now(UTC)
    with use_ledger(ledger):
        with usage_scope("rca", incident_id="inc-1", request_id="inc-1:1"):
            llm_usage.record(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, input_tokens=1200,
                                        cached_input_tokens=200, output_tokens=300, cost_usd=0.0031, latency_ms=4200))
            llm_usage.record(UsageEvent(kind="llm", model="gpt-6-luna", ok=False, error="TimeoutError", latency_ms=120000))
        with usage_scope("chat", session_id="s1", request_id="q1", username="sre1"):
            llm_usage.record(UsageEvent(kind="embedding", model="text-embedding-3-small", ok=True, input_tokens=40,
                                        cost_usd=0.0000008))
    got = ledger.events(now - timedelta(minutes=1), now + timedelta(minutes=1))
    assert [(e.component, e.kind, e.ok, e.incident_id, e.username) for e in got] == [
        ("rca", "llm", True, "inc-1", None), ("rca", "llm", False, "inc-1", None),
        ("chat", "embedding", True, None, "sre1")]
    first = got[0]
    assert (first.input_tokens, first.cached_input_tokens, first.output_tokens, first.latency_ms) == (1200, 200, 300, 4200)
    assert first.cost_usd == pytest.approx(0.0031) and first.at.tzinfo is not None
    assert got[1].error == "TimeoutError"

    out = llm_usage.summary(1, settings=Settings(_env_file=None), ledger=ledger)
    assert out.storage == "postgres" and out.totals.calls == 3 and out.totals.failed_calls == 1
    assert out.top_incidents[0].incident_id == "inc-1"


def test_runtime_cannot_update_or_delete(persistence_db, persistence_urls):
    llm_usage_ledger = PostgresLedger(persistence_db)
    llm_usage_ledger.add(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, cost_usd=0.01))
    for statement in ("UPDATE llm_usage SET cost_usd = 0", "DELETE FROM llm_usage", "TRUNCATE llm_usage"):
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(statement)


def test_bad_rows_rejected_by_constraints(persistence_db):
    ledger = PostgresLedger(persistence_db)
    with pytest.raises(errors.CheckViolation):
        ledger.add(UsageEvent(kind="llm", model="gpt-6-luna", ok=True, cost_usd=-1))
