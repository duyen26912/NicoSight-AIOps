"""G5-03: post-mortem trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Revision còn sau restart, hai SRE lưu cùng lúc chỉ một người thắng, backend không sửa / xoá được revision cũ,
revision và audit cùng commit hoặc cùng rollback. G6-9: vòng review đọc lại được sau restart, `review_status` không
nằm trong jsonb `incidents.data`, backend không sửa / xoá được review.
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
from src.models.postmortem import PostMortemSections, PostMortemUpdate, ReviewRequest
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


# ---------------- G6-9: review sau sự cố trên Postgres ----------------
def review(svc: PostMortemService, inc: str, action: str, revision: int, reason: str | None = None):
    return svc.review(inc, ReviewRequest(action=action, revision=revision, reason=reason), "lead1", "lead")


def test_review_cycle_survives_restart_and_list_status_is_one_query(persistence_db):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    review(svc, inc, "return", 1, "Thiếu bằng chứng")
    assert service(persistence_db).get(inc).review_status == "changes_requested"  # tiến trình mới đọc từ DB
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=1), "sre2", "sre")
    review(svc, inc, "close", 2)

    again = service(persistence_db)
    pm = again.get(inc)
    assert pm.review_status == "closed" and [(r.seq, r.action, r.revision) for r in pm.reviews] == [
        (1, "return", 1), (2, "close", 2)]
    assert again.review_statuses(again.incidents.list_incidents()) == {inc: "closed"}
    with pytest.raises(PostMortemError) as e:
        again.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=2), "sre1", "sre")
    assert e.value.code == "POSTMORTEM_CLOSED"
    assert review(again, inc, "reopen", 2, "Bổ sung số liệu").review_status == "in_review"
    kinds = [x.kind for x in again.incidents.get_incident(inc).timeline]
    assert kinds.count("postmortem_saved") == 2 and kinds[-1] == "review_reopened"
    assert [(r.outcome, r.detail.get("action")) for r in again.audit.records() if r.action == "postmortem.review"] == [
        ("ok", "return"), ("ok", "close"), ("ok", "reopen")]
    assert again.audit.verify() is None


def test_review_status_not_stored_in_incident_document(persistence_db, persistence_urls):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    review(svc, inc, "close", 1)
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
        data = conn.execute("SELECT data FROM incidents WHERE id = %s", (inc,)).fetchone()[0]
    assert "review_status" not in data


def test_runtime_role_cannot_rewrite_reviews(persistence_db, persistence_urls):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    review(svc, inc, "close", 1)
    url = persistence_urls["TEST_DATABASE_URL"]
    for statement in ("UPDATE postmortem_reviews SET action = 'reopen'", "DELETE FROM postmortem_reviews",
                      "TRUNCATE postmortem_reviews"):
        with psycopg.connect(url) as conn, pytest.raises(errors.InsufficientPrivilege):
            conn.execute(statement)
    with psycopg.connect(url) as conn, pytest.raises(errors.CheckViolation):  # trả lại bắt buộc có lý do
        conn.execute("INSERT INTO postmortem_reviews (incident_id, seq, action, revision, actor) "
                     "VALUES (%s, 2, 'return', 1, 'lead1')", (inc,))


# ---------------- PRD v2.39: đóng sớm / yêu cầu post-mortem (migration 014) ----------------
def test_waive_and_require_persist_with_null_revision(persistence_db, persistence_urls):
    svc = service(persistence_db)
    inc = ended_incident(svc)
    start = svc.get(inc).review_status
    first, second = ("waive", "require") if start == "pending" else ("require", "waive")
    review(svc, inc, first, 0, "Lý do 1")
    review(svc, inc, second, 0, "Lý do 2")
    again = service(persistence_db)
    pm = again.get(inc)
    assert [(r.action, r.revision) for r in pm.reviews] == [(first, None), (second, None)]
    assert pm.review_status == start and again.review_statuses([again.incidents.get_incident(inc)]) == {inc: start}
    assert again.audit.verify() is None


@pytest.mark.parametrize("action, revision", [("waive", 1), ("require", 1), ("close", None), ("return", None)])
def test_db_ties_revision_to_action(persistence_db, persistence_urls, action, revision):
    """CHECK của migration 014: waive / require không gắn revision, các thao tác khác bắt buộc có."""
    svc = service(persistence_db)
    inc = ended_incident(svc)
    svc.save(inc, PostMortemUpdate(sections=SECTIONS, base_revision=0), "sre1", "sre")
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
        with pytest.raises(errors.CheckViolation):
            conn.execute(
                "INSERT INTO postmortem_reviews (incident_id, seq, action, revision, reason, actor) "
                "VALUES (%s, 1, %s, %s, 'x', 'lead1')", (inc, action, revision))
