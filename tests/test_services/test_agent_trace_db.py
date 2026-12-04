"""G5-30: sổ `agent_steps` trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Ghi / đọc lại đủ cột (jsonb, thời gian có múi giờ), trùng (incident, generation, seq) bị bỏ qua, backend
(aiops_runtime) không sửa / xoá được dòng đã ghi, pipeline ghi qua thread nền rồi API đọc thấy ngay khi xong.
"""

from __future__ import annotations

import psycopg
import pytest
from psycopg import errors

from src.services import agent_trace, tracing
from src.services.agent_trace import PostgresStepLedger, run_scope, use_ledger


def test_roundtrip_through_observe(persistence_db):
    ledger = PostgresStepLedger(persistence_db)
    with use_ledger(ledger), run_scope("inc-db", 2):
        with tracing.observe("investigate", as_type="chain", metadata={"run_index": 0}):
            with tracing.observe("llm", as_type="generation", model="gpt-6-luna",
                                 input=[{"role": "system", "content": "x"}]) as gen:
                gen.update(output='{"thought": "t"}', usage_details={"input": 900, "input_cached_tokens": 100,
                                                                      "output": 200}, cost_details={"total": 0.012})
            with tracing.observe("tool:get_traces", as_type="tool", input={"service": "a"}) as sp:
                sp.update(output={"ok": False}, level="WARNING", status_message="no_data")
    trace = agent_trace.get_trace("inc-db", ledger=ledger)
    assert trace.storage == "postgres" and trace.status == "done" and trace.generations == [2]
    inv, llm, tool = trace.steps
    assert (inv.name, inv.parent_seq, inv.metadata) == ("investigate", None, {"run_index": 0})
    assert (llm.parent_seq, llm.input, llm.output, llm.tokens, llm.model) == (1, {"messages": 1}, '{"thought": "t"}',
                                                                             1200, "gpt-6-luna")
    assert llm.cost_usd == pytest.approx(0.012) and llm.started_at.tzinfo is not None
    assert (tool.status, tool.status_message, tool.output, tool.stage) == ("warning", "no_data", {"ok": False},
                                                                          "investigate")
    assert trace.cost_usd == pytest.approx(0.012) and trace.tool_calls == 1


def test_duplicate_seq_is_ignored(persistence_db):
    ledger = PostgresStepLedger(persistence_db)
    with use_ledger(ledger), run_scope("inc-dup", 1), tracing.observe("topology"):
        pass
    rec = ledger.steps("inc-dup")[0]
    ledger.add(rec)
    assert len(ledger.steps("inc-dup")) == 1


def test_runtime_cannot_update_or_delete(persistence_db, persistence_urls):
    with use_ledger(PostgresStepLedger(persistence_db)), run_scope("inc-ro", 1), tracing.observe("topology"):
        pass
    for statement in ("UPDATE agent_steps SET status = 'ok'", "DELETE FROM agent_steps", "TRUNCATE agent_steps"):
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(statement)
