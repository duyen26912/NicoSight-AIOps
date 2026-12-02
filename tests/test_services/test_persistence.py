"""G3-13: persistence, concurrency, append-only enforcement and DB tamper detection."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from psycopg import errors, sql

from scripts.migrate_db import migrate
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalError, ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.proposal import ProposalCreate
from src.models.rca import RCAResult
from src.services.db import AuditRepository, Database, IncidentRepository, ProposalRepository
from src.services.incident_service import IncidentService

ROOT = Path(__file__).resolve().parents[2]


def services(database, **kwargs):
    incidents = IncidentService(repository=IncidentRepository(database), **kwargs)
    audit = AuditLog(repository=AuditRepository(database))
    executor = FakeExecutor()
    proposals = ProposalService(
        incidents=_IncidentServiceGateway(incidents),
        store=ProposalRepository(database),
        audit=audit,
        executor=executor,
        runner=lambda fn: fn(),
    )
    return incidents, proposals, audit


def alert(key="fp-1", **kwargs):
    return Alert(source="alertmanager", dedup_key=key, name="HighLatency", service="paymentservice", **kwargs)


def test_restart_keeps_incident_alert_rca_proposal_timeline_and_audit(persistence_db, persistence_urls):
    incidents, proposals, audit = services(persistence_db)
    result = incidents.ingest(alert())
    inc_id = result.incident.id
    gen = incidents.start_diagnosis(inc_id, "test").generation
    rca = RCAResult(incident_id=inc_id, mode="live", uncertain_reason="insufficient_sources")
    incidents.finish_diagnosis(inc_id, gen, rca)
    incidents.set_diagnosis_status(inc_id, gen, "uncertain")
    draft = proposals.create(inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    proposals.submit(draft.id, "sre1", "sre")
    before = incidents.get_incident(inc_id).model_dump(mode="json")
    original_audit = audit.records()
    persistence_db.close()

    # A new process reads the complete persisted incident through the same API
    # model, with no inherited dictionaries or cached singleton services.
    code = (
        "import json,os,sys; sys.stdout.reconfigure(encoding='utf-8'); from src.services.db import Database,IncidentRepository; "
        "from src.services.incident_service import IncidentService; "
        "d=Database(os.environ['TEST_DATABASE_URL']); "
        f"print(IncidentService(repository=IncidentRepository(d)).get_incident({inc_id!r}).model_dump_json()); d.close()"
    )
    read = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert read.returncode == 0, read.stderr
    assert json.loads(read.stdout) == before

    restarted = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        inc2, prop2, audit2 = services(restarted)
        assert inc2.ingest(alert()).outcome == "updated"  # dedup survives restart
        assert prop2.get(draft.id).status == "pending"
        assert audit2.records() == original_audit
        prop2.reject(draft.id, "lead1", "lead", "needs investigation")
        assert audit2.verify() is None
        assert audit2.records()[len(original_audit)].prev_hash == original_audit[-1].hash
        assert inc2.get_incident(inc_id).status == "rejected"
    finally:
        restarted.close()


def test_concurrent_instances_deduplicate_and_approve_only_once(persistence_db, persistence_urls):
    other = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        a, pa, audit = services(persistence_db)
        b, pb, _ = services(other)
        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(lambda svc: svc.ingest(alert()), [a, b]))
        assert sorted(r.outcome for r in results) == ["created", "updated"]
        assert len(b.list_incidents()) == len(b.list_alerts()) == 1
        inc_id = results[0].incident.id
        p = pa.create(inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
        pa.submit(p.id, "sre1", "sre")

        def approve(service):
            try:
                return service.approve(p.id, "lead1", "lead").status
            except ProposalError as exc:
                return exc.status

        with ThreadPoolExecutor(2) as workers:
            outcomes = list(workers.map(approve, [pa, pb]))
        assert 409 in outcomes
        assert len([r for r in audit.records() if r.action == "executor.run"]) == 1
        assert audit.verify() is None
        assert any(r.action == "proposal.approve" and r.outcome == "blocked" for r in audit.records())
    finally:
        other.close()


def test_audit_concurrent_writers_and_rollback(persistence_db):
    _, _, audit = services(persistence_db)
    with ThreadPoolExecutor(6) as workers:
        list(
            workers.map(
                lambda i: AuditLog(repository=AuditRepository(persistence_db)).append("sre1", "test", str(i)), range(30)
            )
        )
    assert [r.id for r in audit.records()] == list(range(1, 31))
    assert audit.verify() is None
    with pytest.raises(RuntimeError):
        with persistence_db.transaction():
            audit.append("system", "rolled-back")
            raise RuntimeError("abort transaction")
    assert len(audit) == 30
    assert audit.latest(0) == []
    assert [r.id for r in audit.latest(2)] == [30, 29]


def test_proposal_and_audit_roll_back_together_on_storage_failure(persistence_db, monkeypatch):
    incidents, proposals, audit = services(persistence_db)
    inc_id = incidents.ingest(alert()).incident.id
    before = incidents.get_incident(inc_id)

    def fail(*args, **kwargs):
        raise RuntimeError("audit storage failure")

    monkeypatch.setattr(audit._repository, "append", fail)
    with pytest.raises(RuntimeError, match="audit storage"):
        proposals.create(inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    assert proposals.store.all() == []
    assert incidents.get_incident(inc_id) == before
    assert len(audit) == 0


def test_audit_normalizes_timestamp_before_hashing(persistence_db):
    clock = lambda: datetime(2026, 11, 23, 10, 0, tzinfo=timezone(timedelta(hours=7)))  # noqa: E731
    log = AuditLog(repository=AuditRepository(persistence_db), clock=clock)
    record = log.append("system", "test")
    assert record.at == datetime(2026, 11, 23, 3, 0, tzinfo=UTC)
    assert log.verify() is None


def test_audit_permissions_and_trigger_even_after_accidental_grant(persistence_db, persistence_urls):
    AuditLog(repository=AuditRepository(persistence_db)).append("system", "test")
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
        assert conn.execute(
            "SELECT has_table_privilege(current_user,'audit_log','SELECT'), "
            "has_table_privilege(current_user,'audit_log','INSERT'), "
            "has_table_privilege(current_user,'audit_log','UPDATE'), "
            "has_table_privilege(current_user,'audit_log','DELETE'), "
            "has_table_privilege(current_user,'audit_log','TRUNCATE')"
        ).fetchone() == (True, True, False, False, False)
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        conn.execute("GRANT UPDATE, DELETE, TRUNCATE ON audit_log TO aiops_runtime")
    try:
        for statement in ("UPDATE audit_log SET actor='tampered'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
            with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
                with pytest.raises(errors.InsufficientPrivilege, match="append-only"):
                    conn.execute(statement)
    finally:
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
            conn.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM aiops_runtime")


def test_verify_db_script_detects_superuser_tampering(persistence_db, persistence_urls):
    audit = AuditLog(repository=AuditRepository(persistence_db))
    for _ in range(3):
        audit.append("sre1", "test")
    env = {**os.environ, "DATABASE_URL": persistence_urls["TEST_DATABASE_URL"]}

    def verify():
        return subprocess.run(
            [sys.executable, "scripts/verify_audit_chain.py", "--db"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    assert verify().returncode == 0
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_ADMIN"]) as conn:
        assert conn.execute("SELECT current_setting('is_superuser')").fetchone()[0] == "on"
        conn.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_append_only")
        conn.execute("UPDATE audit_log SET actor='tampered' WHERE id=2")
        conn.execute("ALTER TABLE audit_log ENABLE ALWAYS TRIGGER audit_append_only")
    result = verify()
    assert result.returncode == 1 and "id=2" in result.stdout, result.stderr
    assert audit.verify() == 2


@pytest.mark.parametrize("table", ["runbooks", "train_incidents", "rejection_reasons"])
@pytest.mark.parametrize("split", ["dev", "test"])
def test_vector_tables_reject_dev_test_sources(persistence_urls, persistence_db, table, split):
    # G4-06: runbooks / train_incidents chỉ aiops_app ghi được (ingest), nên kiểm ràng buộc split bằng role đó.
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn, pytest.raises(errors.CheckViolation):
        conn.execute(
            sql.SQL("INSERT INTO {} (id,content,source,source_split) VALUES ('x','text','case',%s)").format(
                sql.Identifier(table)
            ),
            (split,),
        )


def test_diagnosis_generation_and_watchdog_survive_restart(persistence_db):
    clock = [1000.0]
    a, _, _ = services(persistence_db, clock=lambda: clock[0], stale_diagnosis_s=10)
    inc_id = a.ingest(alert()).incident.id
    first = a.start_diagnosis(inc_id, "first")
    b, _, _ = services(persistence_db, clock=lambda: clock[0], stale_diagnosis_s=10)
    assert b.start_diagnosis(inc_id, "too soon").outcome == "busy"
    clock[0] += 11
    second = b.start_diagnosis(inc_id, "restart")
    assert second.generation == first.generation + 1
    rca = RCAResult(incident_id=inc_id, mode="live", uncertain_reason="insufficient_sources")
    assert a.finish_diagnosis(inc_id, first.generation, rca) is None
    assert a.finish_diagnosis(inc_id, second.generation, rca) == "diagnosing"


def test_alert_ack_resolve_and_refire_survive_restart(persistence_db):
    a, _, _ = services(persistence_db)
    original = a.ingest(alert())
    assert a.ingest(alert(), "acknowledge").alert.acknowledged
    a.ingest(alert(), "resolve")
    b, _, _ = services(persistence_db)
    assert b.get_incident(original.incident.id).status == "resolved"
    newer = b.ingest(alert(starts_at=original.alert.starts_at + timedelta(minutes=1)))
    assert newer.outcome == "created"
    assert a.ingest(alert()).outcome == "updated"
    assert len(a.list_alerts()) == 2


def test_migration_rejects_runtime_and_modified_history(persistence_urls, tmp_path):
    with pytest.raises(ValueError, match="aiops_app"):
        migrate(persistence_urls["TEST_DATABASE_URL"])
    (tmp_path / "001_persistence.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        migrate(persistence_urls["TEST_DATABASE_URL_APP"], tmp_path)


def test_commander_claim_is_atomic_across_instances_and_survives_restart(persistence_db, persistence_urls):
    """G5-21: hai tiến trình nhận IC cùng lúc → đúng 1 người thắng (advisory STATE_LOCK); audit blocked vẫn commit;
    IC + timeline còn sau restart; người không phải IC không submit được."""
    from src.hitl.commander import CommanderError, CommanderService

    other = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        a, pa, audit = services(persistence_db)
        b, _, audit_b = services(other)
        inc_id = a.ingest(alert("fp-ic")).incident.id
        ca, cb = CommanderService(a, audit=audit), CommanderService(b, audit=audit_b)

        def claim(pair):
            svc, user = pair
            try:
                return svc.claim(inc_id, user, "sre").commander
            except CommanderError as exc:
                return exc.code

        with ThreadPoolExecutor(2) as workers:
            results = list(workers.map(claim, [(ca, "sre1"), (cb, "sre2")]))
        assert "COMMANDER_TAKEN" in results
        winner = next(r for r in results if r != "COMMANDER_TAKEN")

        fresh, _, fresh_audit = services(persistence_db)  # "restart": đọc lại từ DB
        inc = fresh.get_incident(inc_id)
        assert inc.commander == winner and inc.commander_since is not None
        assert "commander_assigned" in [e.kind for e in inc.timeline]
        records = [r for r in fresh_audit.records() if r.action == "incident.commander"]
        assert sorted(r.outcome for r in records) == ["blocked", "ok"]
        assert fresh_audit.verify() is None

        loser = "sre2" if winner == "sre1" else "sre1"
        p = pa.create(inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), loser, "sre")
        with pytest.raises(ProposalError) as e:
            pa.submit(p.id, loser, "sre")
        assert e.value.code == "NOT_COMMANDER"
        assert pa.get(p.id).status == "draft"
    finally:
        other.close()
