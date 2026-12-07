"""Incident Commander (G5-21): luật trong policy, CommanderService (claim / transfer + audit), tự nhận khi submit."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.hitl import policy
from src.hitl.audit import AuditLog
from src.hitl.commander import AUDIT_ACTION, CommanderError, CommanderService
from src.hitl.executor import FakeExecutor
from src.hitl.policy import PolicyError
from src.hitl.proposals import ProposalError, ProposalService, _IncidentServiceGateway
from src.models.incident import Alert, CommanderRequest
from src.models.proposal import ProposalCreate
from src.services.incident_service import IncidentService


def _code(fn, *a) -> str | None:
    try:
        fn(*a)
    except PolicyError as e:
        return e.code
    return None


# ---------------- policy (thuần) ----------------
@pytest.mark.parametrize(
    ("actor", "role", "commander", "code"),
    [
        ("sre1", "sre", None, None),
        ("sre1", "sre", "sre1", "INVALID_STATE"),
        ("sre2", "sre", "sre1", "COMMANDER_TAKEN"),
        ("lead1", "lead", None, "ROLE_FORBIDDEN"),
        ("agent", "sre", None, "ROLE_FORBIDDEN"),
        ("x", "", None, "ROLE_FORBIDDEN"),
    ],
)
def test_check_claim(actor, role, commander, code):
    assert _code(policy.check_claim, actor, role, commander) == code


@pytest.mark.parametrize(
    ("actor", "role", "commander", "to", "to_role", "reason", "code"),
    [
        ("sre1", "sre", "sre1", "sre2", "sre", "hết ca", None),  # IC chuyển
        ("lead1", "lead", "sre1", "sre2", "sre", "sre1 vắng", None),  # Lead gán lại
        ("lead1", "lead", None, "sre2", "sre", "giao việc", None),  # Lead giao khi chưa có IC
        ("sre2", "sre", "sre1", "sre2", "sre", "tôi làm", "NOT_COMMANDER"),  # SRE khác giành
        ("sre2", "sre", None, "sre2", "sre", "tôi làm", "NOT_COMMANDER"),  # SRE: chưa có IC thì dùng claim
        ("sre1", "sre", "sre1", "sre2", "sre", "  a ", "VALIDATION_ERROR"),  # thiếu lý do
        ("sre1", "sre", "sre1", "lead1", "lead", "lên lead", "VALIDATION_ERROR"),  # người nhận không phải SRE
        ("sre1", "sre", "sre1", "ghost", None, "không ai", "VALIDATION_ERROR"),  # tài khoản không tồn tại
        ("lead1", "lead", "sre1", "sre1", "sre", "giữ nguyên", "INVALID_STATE"),  # đã là IC
        ("agent", "sre", "sre1", "sre2", "sre", "agent chuyển", "ROLE_FORBIDDEN"),
    ],
)
def test_check_transfer(actor, role, commander, to, to_role, reason, code):
    assert _code(policy.check_transfer, actor, role, commander, to, to_role, reason) == code


def test_check_submit_commander():
    assert _code(policy.check_submit_commander, "sre1", None) is None
    assert _code(policy.check_submit_commander, "sre1", "sre1") is None
    assert _code(policy.check_submit_commander, "sre2", "sre1") == "NOT_COMMANDER"


@pytest.mark.parametrize(
    "body",
    [
        {"action": "transfer", "to": "sre2"},  # thiếu lý do
        {"action": "transfer", "to": "sre2", "reason": "ab"},
        {"action": "transfer", "reason": "thiếu người nhận"},
        {"action": "claim", "to": "sre2"},  # claim không nhận to
        {"action": "approve"},
        {"action": "claim", "extra": 1},
    ],
)
def test_request_schema_rejects_bad_bodies(body):
    with pytest.raises(ValueError):
        CommanderRequest.model_validate(body)


# ---------------- service ----------------
@pytest.fixture
def env():
    incidents = IncidentService()
    audit = AuditLog()
    inc = incidents.ingest(Alert(source="alertmanager", dedup_key="fp-ic", name="HighErrorRate", service="cartservice"))
    svc = CommanderService(incidents, audit=audit)
    return incidents, audit, svc, inc.incident.id


def _records(audit, outcome=None):
    return [r for r in audit.records() if r.action == AUDIT_ACTION and (outcome is None or r.outcome == outcome)]


def test_claim_sets_commander_timeline_and_audit(env):
    incidents, audit, svc, inc_id = env
    inc = svc.claim(inc_id, "sre1", "sre")
    assert inc.commander == "sre1" and inc.commander_since is not None
    assert incidents.get_incident(inc_id).timeline[-1].kind == "commander_assigned"
    [rec] = _records(audit)
    assert (rec.actor, rec.target, rec.outcome, rec.detail["op"], rec.detail["role"]) == ("sre1", inc_id, "ok", "claim", "sre")


def test_blocked_claim_is_audited_and_changes_nothing(env):
    incidents, audit, svc, inc_id = env
    svc.claim(inc_id, "sre1", "sre")
    for actor, role, code in [("sre2", "sre", "COMMANDER_TAKEN"), ("lead1", "lead", "ROLE_FORBIDDEN")]:
        with pytest.raises(CommanderError) as e:
            svc.claim(inc_id, actor, role)
        assert e.value.code == code and e.value.audited
    assert incidents.get_incident(inc_id).commander == "sre1"
    assert [r.detail["code"] for r in _records(audit, "blocked")] == ["COMMANDER_TAKEN", "ROLE_FORBIDDEN"]
    assert audit.verify() is None


def test_claim_unknown_incident_is_404_and_audited(env):
    _, audit, svc, _ = env
    with pytest.raises(CommanderError) as e:
        svc.claim("inc-nope", "sre1", "sre")
    assert e.value.status == 404
    assert _records(audit, "blocked")[0].target == "inc-nope"


def test_transfer_by_commander_and_reassign_by_lead(env):
    incidents, audit, svc, inc_id = env
    svc.claim(inc_id, "sre1", "sre")
    assert svc.transfer(inc_id, "sre1", "sre", "sre2", "hết ca trực").commander == "sre2"
    assert svc.transfer(inc_id, "lead1", "lead", "sre1", "sre2 mất kết nối").commander == "sre1"
    ok = _records(audit, "ok")
    assert [(r.detail["op"], r.detail.get("from"), r.detail["to"]) for r in ok] == [
        ("claim", None, "sre1"), ("transfer", "sre1", "sre2"), ("transfer", "sre2", "sre1")]
    assert ok[-1].detail["reason"] == "sre2 mất kết nối"
    assert [e.kind for e in incidents.get_incident(inc_id).timeline][-2:] == ["commander_transferred"] * 2


def test_transfer_to_non_sre_is_blocked(env):
    incidents, audit, svc, inc_id = env
    svc.claim(inc_id, "sre1", "sre")
    with pytest.raises(CommanderError) as e:
        svc.transfer(inc_id, "sre1", "sre", "lead1", "lên Team Lead")
    assert (e.value.status, e.value.code) == (422, "VALIDATION_ERROR")
    assert incidents.get_incident(inc_id).commander == "sre1"


def test_concurrent_claims_only_one_wins(env):
    incidents, audit, svc, inc_id = env
    barrier = threading.Barrier(2)

    def claim(user):
        barrier.wait()
        try:
            return svc.claim(inc_id, user, "sre").commander
        except CommanderError as e:
            return e.code

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(claim, ["sre1", "sre2"]))
    winner = incidents.get_incident(inc_id).commander
    assert winner in ("sre1", "sre2")
    assert results == sorted([winner, "COMMANDER_TAKEN"])
    assert len(_records(audit, "ok")) == 1 and len(_records(audit, "blocked")) == 1


def test_list_filters_by_commander(env):
    incidents, _, svc, inc_id = env
    svc.claim(inc_id, "sre1", "sre")
    # incident thứ hai: đóng incident đầu (alert resolved) để alert mới không bị gom chung
    incidents.ingest(Alert(source="alertmanager", dedup_key="fp-ic", name="HighErrorRate", service="cartservice",
                           status="resolved"), action="resolve")
    other = incidents.ingest(Alert(source="alertmanager", dedup_key="fp-ic-2", name="X", service="adservice")).incident.id
    assert other != inc_id
    assert [i.id for i in incidents.list_incidents(commander="sre1")] == [inc_id]
    assert [i.id for i in incidents.list_incidents(unassigned=True)] == [other]


def test_check_commander_open():
    assert _code(policy.check_commander_open, "resolved") == "INVALID_STATE"
    # rejected / expired / failed: incident còn mở (tạo đề xuất mới, xử lý tay) nên vẫn nhận / chuyển IC được
    for status in ("new", "diagnosing", "uncertain", "awaiting_approval", "executing", "rejected", "expired", "failed"):
        assert _code(policy.check_commander_open, status) is None


def _resolve(incidents):
    incidents.ingest(Alert(source="alertmanager", dedup_key="fp-ic", name="HighErrorRate", service="cartservice",
                           status="resolved"), action="resolve")


def test_resolved_incident_blocks_claim_and_transfer(env):
    """v2.41: incident đã xử lý xong không cần IC: nhận / giao IC bị chặn (409), có audit, không đổi gì."""
    incidents, audit, svc, inc_id = env
    _resolve(incidents)
    assert incidents.get_incident(inc_id).status == "resolved"
    with pytest.raises(CommanderError) as e:
        svc.claim(inc_id, "sre1", "sre")
    assert (e.value.status, e.value.code) == (409, "INVALID_STATE")
    with pytest.raises(CommanderError) as e:
        svc.transfer(inc_id, "lead1", "lead", "sre2", "giao để viết post-mortem")
    assert (e.value.status, e.value.code) == (409, "INVALID_STATE")
    assert incidents.get_incident(inc_id).commander is None
    assert [r.detail["code"] for r in _records(audit, "blocked")] == ["INVALID_STATE", "INVALID_STATE"]
    # vai trò sai vẫn báo lỗi vai trò trước (không lộ trạng thái cho người không có quyền)
    with pytest.raises(CommanderError) as e:
        svc.claim(inc_id, "lead1", "lead")
    assert e.value.code == "ROLE_FORBIDDEN"


def test_unassigned_filter_skips_resolved(env):
    incidents, _, _, inc_id = env
    assert [i.id for i in incidents.list_incidents(unassigned=True)] == [inc_id]
    _resolve(incidents)
    assert incidents.list_incidents(unassigned=True) == []


# ---------------- submit: chỉ IC, tự nhận khi chưa có ----------------
def _proposals(incidents, audit):
    return ProposalService(
        audit=audit, executor=FakeExecutor(), incidents=_IncidentServiceGateway(incidents), runner=lambda fn: fn()
    )


def test_submit_without_commander_assigns_submitter(env):
    incidents, audit, _, inc_id = env
    proposals = _proposals(incidents, audit)
    p = proposals.create(inc_id, ProposalCreate(action="rollout_restart", target="cartservice"), "sre2", "sre")
    proposals.submit(p.id, "sre2", "sre")
    inc = incidents.get_incident(inc_id)
    assert inc.commander == "sre2"
    assert [e.kind for e in inc.timeline][-2:] == ["commander_assigned", "proposal_submitted"]
    submit = [r for r in audit.records() if r.action == "proposal.submit"][-1]
    assert submit.detail["commander_assigned"] is True


def test_submit_by_non_commander_is_blocked(env):
    incidents, audit, svc, inc_id = env
    proposals = _proposals(incidents, audit)
    svc.claim(inc_id, "sre1", "sre")
    p = proposals.create(inc_id, ProposalCreate(action="rollout_restart", target="cartservice"), "sre2", "sre")
    with pytest.raises(ProposalError) as e:
        proposals.submit(p.id, "sre2", "sre")
    assert (e.value.status, e.value.code) == (403, "NOT_COMMANDER")
    assert proposals.get(p.id).status == "draft"
    assert incidents.get_incident(inc_id).commander == "sre1"
    # IC gửi được đề xuất do người khác (hoặc agent) tạo; không đổi IC, audit ghi commander_assigned = False
    assert proposals.submit(p.id, "sre1", "sre").status == "pending"
    submit = [r for r in audit.records() if r.action == "proposal.submit" and r.outcome == "ok"][-1]
    assert submit.detail["commander_assigned"] is False
