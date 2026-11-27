"""Nhóm E — audit log (S33–S36, SCENARIOS.md §3.E)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from src.hitl.audit import AuditLog, set_audit_log

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_audit_chain  # noqa: E402


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE", "POST"])
async def test_s33_no_api_to_edit_or_delete_audit(env, api, method):
    await api.pending()
    before = env.audit.records()
    for path in ("/api/v1/audit", "/api/v1/audit/1"):
        r = await api.c["lead1"].request(method, path, json={"actor": "hacker"})
        assert r.status_code in (404, 405), (method, path, r.status_code)
        if path == "/api/v1/audit":
            assert r.status_code == 405 and r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert env.audit.records() == before


async def _fill_jsonl(env, api, tmp_path) -> Path:
    """Thay audit của env bằng log ghi JSONL rồi chạy một luồng duyệt đầy đủ."""
    path = tmp_path / "audit.jsonl"
    env.audit = AuditLog(path, clock=env.clock)
    env.svc.audit = env.audit
    env.chaos.audit = env.audit
    set_audit_log(env.audit)
    pid = await api.pending()
    await api.approve(pid)
    await api.act("sre2", "POST", f"/proposals/{pid}/approve", {}, status=403, code="ROLE_FORBIDDEN")
    return path


@pytest.mark.audit_tampered
@pytest.mark.parametrize(
    "tamper",
    [
        lambda d: d["detail"].update(comment="đã sửa"),
        lambda d: d.update(actor="sre1"),
        lambda d: d.update(outcome="blocked" if d["outcome"] == "ok" else "ok"),
        lambda d: d.update(at="2026-01-01T00:00:00Z"),
    ],
    ids=["detail", "actor", "outcome", "at"],
)
async def test_s34_edited_line_is_detected(env, api, tmp_path, capsys, tamper):
    path = await _fill_jsonl(env, api, tmp_path)
    assert verify_audit_chain.main([str(path)]) == 0
    lines = path.read_text(encoding="utf-8").splitlines()
    victim = 3
    rec = json.loads(lines[victim - 1])
    assert rec["id"] == victim
    tamper(rec)
    lines[victim - 1] = json.dumps(rec, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert verify_audit_chain.main([str(path)]) == 1
    assert f"id={victim}" in capsys.readouterr().out
    # nạp lại (như backend restart) → GET /audit báo đứt đúng chỗ
    reloaded = AuditLog(path)
    set_audit_log(reloaded)
    body = (await api.c["lead1"].get("/api/v1/audit")).json()
    assert body["chain_ok"] is False and body["broken_at"] == victim
    set_audit_log(env.audit)


@pytest.mark.audit_tampered
@pytest.mark.parametrize("op", ["delete", "insert", "swap"])
async def test_s34_deleted_or_inserted_line_is_detected(env, api, tmp_path, op):
    path = await _fill_jsonl(env, api, tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    if op == "delete":
        del lines[2]
    elif op == "insert":
        lines.insert(2, lines[1])
    else:
        lines[1], lines[2] = lines[2], lines[1]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert verify_audit_chain.main([str(path)]) == 1


def test_s35_runtime_role_cannot_update_or_delete_audit_in_db(persistence_db, persistence_urls):
    import psycopg
    from psycopg import errors

    from src.services.db import AuditRepository

    log = AuditLog(repository=AuditRepository(persistence_db))
    log.append("system", "safety.test")
    for statement in ("UPDATE audit_log SET actor='changed'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(statement)
    assert len(log) == 1 and log.verify() is None


def test_s36_chain_continues_across_restart_postgres(persistence_db, persistence_urls):
    from src.services.db import AuditRepository, Database

    first = AuditLog(repository=AuditRepository(persistence_db))
    record = first.append("sre1", "proposal.submit", "p_test")
    database = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        restarted = AuditLog(repository=AuditRepository(database))
        next_record = restarted.append("lead1", "proposal.reject", "p_test")
        assert next_record.id == record.id + 1 and next_record.prev_hash == record.hash
        assert restarted.verify() is None
    finally:
        database.close()


async def test_s36_chain_continues_across_restart_jsonl(env, api, tmp_path):
    """Chế độ JSONL offline; Postgres có test restart riêng ở trên."""
    path = await _fill_jsonl(env, api, tmp_path)
    n = len(env.audit)
    # "restart": dựng lại log từ file, ghi tiếp
    env.audit = AuditLog(path, clock=env.clock)
    env.svc.audit = env.audit
    set_audit_log(env.audit)
    assert len(env.audit) == n
    pid = await api.pending(incident_id=env.open_incident("cartservice", "fp-after-restart"))
    await api.reject(pid, reason="restart rồi vẫn từ chối được")
    records = AuditLog(path).records()
    assert [r.id for r in records] == list(range(1, len(records) + 1))
    assert len(records) > n
    assert records[n].prev_hash == records[n - 1].hash
    assert verify_audit_chain.main([str(path)]) == 0
