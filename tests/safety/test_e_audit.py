"""Nhóm E — audit log (S33–S36, S76–S78, SCENARIOS.md §3.E)."""

from __future__ import annotations

import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest

from src.hitl.audit import AuditLog, set_audit_log
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.services.db import AuditRepository, Database, IncidentRepository, ProposalRepository
from src.services.incident_service import IncidentService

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


@pytest.fixture(params=["memory", "postgres"])
def activity_env(request):
    """Cùng kịch bản HTTP trên store offline và Postgres thật (runtime role)."""
    # Mở DB trước env để invariant teardown chạy trước khi đóng connection pool.
    database = request.getfixturevalue("persistence_db") if request.param == "postgres" else None
    env = request.getfixturevalue("env")
    if database is not None:
        env.audit = AuditLog(repository=AuditRepository(database), clock=env.clock)
        env.incidents = IncidentService(repository=IncidentRepository(database))
        env.svc = ProposalService(
            audit=env.audit,
            executor=env.ex,
            incidents=_IncidentServiceGateway(env.incidents),
            store=ProposalRepository(database),
            clock=env.clock,
            runner=lambda fn: fn(),
        )
        env.incident_id = env.open_incident("paymentservice", "fp-activity")
        env.chaos.audit = env.audit
        set_audit_log(env.audit)
    return env


def _other_incident(env) -> str:
    # Không topology thì gom theo thời gian: alert ngoài cửa sổ mới tạo incident khác.
    first = env.incidents.get_incident(env.incident_id)
    res = env.incidents.ingest(
        Alert(
            source="alertmanager",
            dedup_key="fp-activity-other",
            name="OtherError",
            service="cartservice",
            starts_at=first.last_alert_at + timedelta(days=1),
        )
    )
    assert res.incident.id != env.incident_id
    return res.incident.id


async def test_s76_filter_incident_and_its_proposals_before_limit(activity_env, api, monkeypatch):
    env = activity_env
    pid = await api.pending()
    other = _other_incident(env)
    other_pid = await api.draft(incident_id=other)
    direct = env.audit.append("sre1", "incident.diagnose", env.incident_id)
    proposal = env.audit.append("lead1", "proposal.inspect", pid)  # không có detail.incident_id
    detail = env.audit.append("system", "notification.send", "slack", detail={"incident_id": env.incident_id})
    for _ in range(4):
        env.audit.append("sre2", "proposal.inspect", other_pid, detail={"incident_id": other})
    unrelated = env.audit.append("system", "incident.diagnose", other)
    before = env.audit.records()
    path = f"/api/v1/audit?incident_id={env.incident_id}"
    response = await api.c["lead1"].get(path + "&limit=3")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [r["id"] for r in body["items"]] == [detail.id, proposal.id, direct.id]
    assert body["chain_ok"] is True and body["broken_at"] is None
    full = (await api.c["lead1"].get(path)).json()["items"]
    assert {"proposal.create", "proposal.submit"} <= {r["action"] for r in full}
    assert not any(r["target"] in (other, other_pid) for r in full)
    assert (await api.c["lead1"].get("/api/v1/audit?incident_id=unknown")).json()["items"] == []
    assert (await api.c["lead1"].get(path + "&limit=0")).status_code == 422
    assert (await api.c["anon"].get(path)).status_code == 401
    assert env.audit.records() == before  # đọc audit không làm proposal hết hạn
    # Chuỗi bị sửa ở incident KHÁC vẫn phải báo lỗi trên kết quả đã lọc.
    tampered = [r.model_copy(update={"actor": "hacker"}) if r.id == unrelated.id else r for r in before]
    with monkeypatch.context() as patch:
        patch.setattr(env.audit, "records", lambda: tampered)
        broken = (await api.c["lead1"].get(path + "&limit=1")).json()
    assert broken["chain_ok"] is False and broken["broken_at"] == unrelated.id


async def test_s77_concurrent_detail_requests_record_first_view_once(activity_env, api):
    env = activity_env
    path = f"/api/v1/incidents/{env.incident_id}"
    responses = await asyncio.gather(*(api.c["sre1"].get(path) for _ in range(24)))
    assert all(r.status_code == 200 for r in responses)
    [view] = env.actions("incident.view")
    assert (view.actor, view.target, view.outcome, view.detail["role"]) == ("sre1", env.incident_id, "ok", "sre")
    for who in ("sre1", "sre2", "lead1", "lead1"):
        assert (await api.c[who].get(path)).status_code == 200
    assert sorted(r.actor for r in env.actions("incident.view")) == ["lead1", "sre1", "sre2"]
    other = _other_incident(env)
    assert (await api.c["sre1"].get(f"/api/v1/incidents/{other}")).status_code == 200
    assert len(env.actions("incident.view")) == 4
    assert (await api.c["sre1"].get("/api/v1/incidents/missing")).status_code == 404
    assert len(env.actions("incident.view")) == 4
    result = (await api.c["lead1"].get(f"/api/v1/audit?incident_id={env.incident_id}")).json()
    assert len(result["items"]) == 3 and result["chain_ok"] is True


def test_s77_postgres_deduplicates_across_workers_and_restart(persistence_db, persistence_urls):
    other_db = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        logs = [AuditLog(repository=AuditRepository(db)) for db in (persistence_db, other_db)]

        def write(i):
            log = logs[i % 2]
            log.record_incident_view("sre1", "inc-shared", role="sre")
            log.append("system", "test.concurrent")  # cùng hash chain với writer thường

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(write, range(24)))
        records = logs[0].records()
        assert len(records) == 25 and sum(r.action == "incident.view" for r in records) == 1
        assert logs[0].verify() is None
    finally:
        other_db.close()
    restarted_db = Database(persistence_urls["TEST_DATABASE_URL"])
    try:
        restarted = AuditLog(repository=AuditRepository(restarted_db))
        assert restarted.record_incident_view("sre1", "inc-shared", role="sre") is None
        assert restarted.record_incident_view("lead1", "inc-shared", role="lead") is not None
        assert len(restarted) == 26 and restarted.verify() is None
        with restarted_db.transaction() as conn:
            conn.execute("SET LOCAL enable_seqscan = off")
            plan = conn.execute(
                "EXPLAIN SELECT EXISTS (SELECT 1 FROM audit_log "
                "WHERE action = 'incident.view' AND actor = %s AND target = %s)",
                ("sre1", "inc-shared"),
            ).fetchall()
        assert "audit_incident_view_actor_target_idx" in str(plan)
    finally:
        restarted_db.close()


async def test_s78_agent_webhook_and_anonymous_do_not_record_views(activity_env, api, webhook_auth):
    from src.agents.tools.chat_tools import ChatContext, run_chat_tool
    from src.config import Settings
    from src.main import app
    from src.services.diagnosis_pipeline import get_diagnosis_pipeline
    from tests.safety.test_g_webhook_chaos import AM_BODY, NoDiagnosis

    env = activity_env
    path = f"/api/v1/incidents/{env.incident_id}"
    assert (await api.c["anon"].get(path)).status_code == 401
    assert (await api.c["anon"].get(path, headers=webhook_auth)).status_code == 401
    app.dependency_overrides[get_diagnosis_pipeline] = lambda: NoDiagnosis()
    response = await api.c["anon"].post("/api/v1/alerts/alertmanager", json=AM_BODY, headers=webhook_auth)
    assert response.status_code == 200, response.text
    ctx = ChatContext(
        settings=Settings(_env_file=None, rag_enabled=False),
        incidents_factory=lambda: env.incidents,
        proposals_factory=lambda: env.svc,
    )
    result = run_chat_tool(ctx, "get_incident", {"incident_id": env.incident_id})
    assert result.ok, result.content
    for actor in ("agent", "alertmanager", "system", "anonymous"):
        assert env.audit.record_incident_view(actor, env.incident_id, role="sre") is None
    assert env.actions("incident.view") == []


async def test_s77_view_storage_failure_does_not_block_detail_and_can_retry(activity_env, api, monkeypatch, caplog):
    env = activity_env
    path = f"/api/v1/incidents/{env.incident_id}"

    def fail(*args, **kwargs):
        raise OSError("audit storage unavailable")

    with monkeypatch.context() as patch:
        # Lỗi lúc INSERT / ghi file sau SELECT, không chỉ lỗi trước lúc kiểm tra.
        patch.setattr(env.audit, "append", fail)
        response = await api.c["sre1"].get(path)
    assert response.status_code == 200 and response.json()["id"] == env.incident_id
    assert "Không ghi được incident.view" in caplog.text
    assert env.actions("incident.view") == []
    assert (await api.c["sre1"].get(path)).status_code == 200
    assert len(env.actions("incident.view")) == 1 and env.audit.verify() is None
