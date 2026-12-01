"""G5-03: post-mortem trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Revision còn sau restart, hai SRE lưu cùng lúc chỉ một người thắng, backend không sửa / xoá được revision cũ,
revision và audit cùng commit hoặc cùng rollback.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from psycopg import errors

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.postmortem import PostMortemSections, PostMortemUpdate
from src.services.db import AuditRepository, IncidentRepository, ProposalRepository
from src.services.incident_service import IncidentService
from src.services.postmortem import PostMortemError, PostMortemService

SECTIONS = PostMortemSections(timeline="t", root_cause="r", remediation="m", outcome="o")


def service(database) -> PostMortemService:
    incidents = IncidentService(repository=IncidentRepository(database))
    audit = AuditLog(repository=AuditRepository(database))
    proposals = ProposalService(incidents=_IncidentServiceGateway(incidents), store=ProposalRepository(database),
                                audit=audit, executor=FakeExecutor(), runner=lambda fn: fn())
    return PostMortemService(incidents, proposals, audit, database)


def ended_incident(svc: PostMortemService) -> str:
    a = dict(source="alertmanager", dedup_key="fp-pm", name="HighErrorRate", service="cartservice")
    inc = svc.incidents.ingest(Alert(**a)).incident.id
    svc.incidents.ingest(Alert(**a, status="resolved"), action="resolve")
    return inc


def saves(svc: PostMortemService) -> list:
    return [r for r in svc.audit.records() if r.action == "postmortem.save"]


def test_revisions_survive_restart_and_conflict_is_audited(persistence_db):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    assert svc.get(inc).status == "draft"
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    svc.save(inc, PostMortemUpdate(sections=SECTIONS.model_copy(update={"outcome": "o2"}), base_revision=1), "sre2", "sre")

    again = service(persistence_db)  # tiến trình mới, không có cache
    pm = again.get(inc)
    assert (pm.status, pm.revision, pm.saved_by, pm.sections.outcome) == ("saved", 2, "sre2", "o2")
    with pytest.raises(PostMortemError) as e:
        again.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=1), "sre1", "sre")
    assert e.value.code == "POSTMORTEM_CONFLICT"
    assert [(r.outcome, r.detail.get("revision") or r.detail.get("code")) for r in saves(again)] == [
        ("ok", 1), ("ok", 2), ("blocked", "POSTMORTEM_CONFLICT")]
    assert again.audit.verify() is None


def test_concurrent_saves_from_same_revision_only_one_wins(persistence_db):
    inc = ended_incident(service(persistence_db))

    def save(user):
        try:
            return service(persistence_db).save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), user, "sre")
        except PostMortemError as e:
            return e.code

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(save, ["sre1", "sre2", "sre1", "sre2"]))
    assert sum(not isinstance(r, str) for r in results) == 1
    assert sorted(r for r in results if isinstance(r, str)) == ["POSTMORTEM_CONFLICT"] * 3
    assert service(persistence_db).get(inc).revision == 1


def test_revision_and_audit_roll_back_together(persistence_db, monkeypatch):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    before = len(svc.audit)

    def broken(*args, **kwargs):
        raise RuntimeError("audit storage down")

    monkeypatch.setattr(svc.audit, "append", broken)
    with pytest.raises(RuntimeError):
        svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    fresh = service(persistence_db)
    assert fresh.get(inc).status == "draft" and len(fresh.audit) == before


def test_runtime_role_cannot_rewrite_revisions(persistence_db, persistence_urls):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    for statement in ("UPDATE postmortems SET saved_by = 'x'", "DELETE FROM postmortems", "TRUNCATE postmortems"):
        with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute(statement)
