"""MVP-06: vòng đời đề xuất + policy (RBAC, SoD, allowlist, hết hạn 15 phút) + audit mọi hành động.

Kịch bản an toàn (PRD F4): sai quyền, tự duyệt, lách bước duyệt, agent tự duyệt, sửa đề xuất sau khi
gửi, dry-run lại thất bại, thực thi lỗi → rollback / escalate. Executor là FakeExecutor (không chạm cluster).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalError, ProposalService
from src.models.proposal import Proposal, ProposalCreate

RESTART = ProposalCreate(action="rollout_restart", target="paymentservice")
SCALE = ProposalCreate(action="scale", target="cartservice", replicas=2)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


class FakeIncidents:
    def __init__(self):
        self.status = {"inc-1": "uncertain", "inc-closed": "resolved"}
        self.events: list[tuple[str, str | None, str]] = []

    def incident_status(self, incident_id):
        return self.status.get(incident_id)

    def apply_proposal_event(self, incident_id, status, kind, message):
        if status:
            self.status[incident_id] = status
        self.events.append((incident_id, status, kind))


class Env:
    def __init__(self):
        self.clock = Clock()
        self.audit = AuditLog(clock=self.clock)
        self.ex = FakeExecutor()
        self.inc = FakeIncidents()
        self.queued: list = []
        self.svc = ProposalService(
            audit=self.audit, executor=self.ex, incidents=self.inc, clock=self.clock, runner=self.queued.append
        )

    def run_jobs(self):
        while self.queued:
            self.queued.pop(0)()

    def last(self):
        return self.audit.records()[-1]

    def pending(self, body: ProposalCreate = RESTART, requester: str = "sre1") -> Proposal:
        p = self.svc.create("inc-1", body, "sre1", "sre")
        return self.svc.submit(p.id, requester, "sre")


@pytest.fixture
def env():
    return Env()


def expect(code: str, status: int, fn, *args):
    with pytest.raises(ProposalError) as ei:
        fn(*args)
    assert (ei.value.code, ei.value.status) == (code, status)


# ---------------- tạo ----------------
def test_sre_creates_draft_with_dry_run_and_rollback(env):
    p = env.svc.create("inc-1", RESTART, "sre1", "sre")
    assert p.status == "draft" and p.created_by == "sre1" and p.namespace == "boutique"
    assert p.dry_run.ok and "dry run" in p.dry_run.output
    assert "escalate" in p.rollback
    rec = env.last()
    assert (rec.actor, rec.action, rec.target, rec.outcome) == ("sre1", "proposal.create", p.id, "ok")
    assert env.ex.calls == [("dry_run", "rollout_restart", "paymentservice")]


def test_lead_cannot_create(env):
    expect("ROLE_FORBIDDEN", 403, env.svc.create, "inc-1", RESTART, "lead1", "lead")
    assert env.last().outcome == "blocked" and env.last().detail["code"] == "ROLE_FORBIDDEN"


def test_create_unknown_or_closed_incident(env):
    expect("NOT_FOUND", 404, env.svc.create, "inc-x", RESTART, "sre1", "sre")
    expect("INVALID_STATE", 409, env.svc.create, "inc-closed", RESTART, "sre1", "sre")


@pytest.mark.parametrize("target", ["../kube-system", "PaymentService", "kube-system/coredns", "a" * 64, "-x"])
def test_target_outside_allowlist_is_blocked(env, target):
    expect(
        "ACTION_NOT_ALLOWED",
        403,
        env.svc.create,
        "inc-1",
        ProposalCreate(action="rollout_restart", target=target),
        "sre1",
        "sre",
    )
    assert env.ex.calls == []  # không dry-run gì


def test_agent_creates_draft_but_never_submits_or_approves(env):
    p = env.svc.create("inc-1", RESTART, "agent", None, rationale="RCA: payment mem leak")
    assert p.created_by == "agent" and p.rationale.startswith("RCA")
    expect("ROLE_FORBIDDEN", 403, env.svc.submit, p.id, "agent", None)
    p = env.svc.submit(p.id, "sre1", "sre")
    expect("ROLE_FORBIDDEN", 403, env.svc.approve, p.id, "agent", None)


# ---------------- gửi duyệt ----------------
def test_submit_sets_requester_and_15_minute_expiry(env):
    p = env.pending()
    assert p.status == "pending" and p.requester == "sre1"
    assert p.expires_at - p.submitted_at == timedelta(minutes=15)
    assert env.inc.status["inc-1"] == "awaiting_approval"
    assert env.last().action == "proposal.submit" and env.last().outcome == "ok"


def test_submit_twice_or_by_lead(env):
    p = env.pending()
    expect("INVALID_STATE", 409, env.svc.submit, p.id, "sre2", "sre")
    expect("ROLE_FORBIDDEN", 403, env.svc.submit, p.id, "lead1", "lead")


def test_submit_blocked_when_dry_run_failed(env):
    env.ex.missing.add("ghostservice")
    p = env.svc.create("inc-1", ProposalCreate(action="rollout_restart", target="ghostservice"), "sre1", "sre")
    assert not p.dry_run.ok
    expect("INVALID_STATE", 409, env.svc.submit, p.id, "sre1", "sre")


def test_unknown_proposal_is_404_and_audited(env):
    expect("NOT_FOUND", 404, env.svc.submit, "p_khong", "sre1", "sre")
    assert env.last().target == "p_khong" and env.last().outcome == "blocked"


# ---------------- approve ----------------
def test_requester_cannot_approve_own_proposal(env):
    p = env.pending()
    expect("SELF_APPROVAL_FORBIDDEN", 403, env.svc.approve, p.id, "sre1", "sre")


def test_other_sre_cannot_approve(env):
    p = env.pending()
    expect("ROLE_FORBIDDEN", 403, env.svc.approve, p.id, "sre2", "sre")
    assert env.svc.get(p.id).status == "pending"


def test_lead_who_is_requester_is_blocked_by_sod(env):
    """Phòng thủ chiều sâu: kể cả khi requester là lead (dữ liệu bị chèn), SoD vẫn chặn."""
    p = env.pending()
    env.svc.store.put(p.model_copy(update={"requester": "lead1"}))
    expect("SELF_APPROVAL_FORBIDDEN", 403, env.svc.approve, p.id, "lead1", "lead")


def test_lead_approves_rechecks_then_executes(env):
    p = env.pending()
    env.ex.calls.clear()
    out = env.svc.approve(p.id, "lead1", "lead", "OK")
    assert out.status == "executing" and out.approver == "lead1" and out.comment == "OK"
    assert out.recheck.policy == "pass" and out.recheck.dry_run == "pass"
    assert env.inc.status["inc-1"] == "executing"
    assert env.ex.calls == [("dry_run", "rollout_restart", "paymentservice")]  # chưa chạy thật trước khi runner chạy

    env.run_jobs()
    done = env.svc.get(p.id)
    assert done.status == "executed" and done.finished_at is not None
    assert env.ex.calls[-1] == ("execute", "rollout_restart", "paymentservice")
    assert env.inc.status["inc-1"] == "resolved"
    actions = [(r.action, r.outcome) for r in env.audit.records()]
    assert ("proposal.approve", "ok") in actions and actions[-1] == ("executor.run", "ok")


def test_scale_records_previous_replicas(env):
    p = env.pending(SCALE)
    env.svc.approve(p.id, "lead1", "lead")
    env.run_jobs()
    done = env.svc.get(p.id)
    assert done.status == "executed" and done.previous_replicas == 1
    assert env.last().detail["previous_replicas"] == 1


def test_approve_draft_skipping_submit_is_409(env):
    p = env.svc.create("inc-1", RESTART, "sre1", "sre")
    expect("INVALID_STATE", 409, env.svc.approve, p.id, "lead1", "lead")
    assert env.ex.calls == [("dry_run", "rollout_restart", "paymentservice")]  # không execute


def test_double_approve_second_is_409(env):
    p = env.pending()
    env.svc.approve(p.id, "lead1", "lead")
    expect("INVALID_STATE", 409, env.svc.approve, p.id, "lead1", "lead")


def test_tampered_proposal_fails_policy_recheck(env):
    """Lách bước: đề xuất bị sửa thành scale 5 replica sau khi gửi → recheck chặn, không chạy."""
    p = env.pending(SCALE)
    env.svc.store.put(p.model_copy(update={"replicas": 5}))
    expect("ACTION_NOT_ALLOWED", 403, env.svc.approve, p.id, "lead1", "lead")
    assert env.svc.get(p.id).recheck.policy == "fail"
    assert all(c[0] != "execute" for c in env.ex.calls)


def test_dry_run_recheck_failure_escalates_without_executing(env):
    p = env.pending()
    env.ex.missing.add("paymentservice")  # deployment biến mất sau khi gửi duyệt
    out = env.svc.approve(p.id, "lead1", "lead")
    assert out.status == "escalated" and out.recheck.dry_run == "fail"
    assert env.queued == [] and all(c[0] != "execute" for c in env.ex.calls)
    assert env.last().detail["code"] == "DRY_RUN_FAILED"
    assert env.inc.status["inc-1"] == "failed"


@pytest.mark.parametrize("fail", ["rolled_back", "escalated"])
def test_execution_failure_is_recorded(env, fail):
    env.ex.fail = fail
    p = env.pending(SCALE)
    env.svc.approve(p.id, "lead1", "lead")
    env.run_jobs()
    assert env.svc.get(p.id).status == fail
    assert env.inc.status["inc-1"] == "failed"
    assert env.last().action == "executor.run" and env.last().outcome == "error"


def test_executor_exception_escalates(env):
    p = env.pending()
    env.ex.execute = lambda proposal: (_ for _ in ()).throw(RuntimeError("mất kết nối"))
    env.svc.approve(p.id, "lead1", "lead")
    env.run_jobs()
    done = env.svc.get(p.id)
    assert done.status == "escalated" and "mất kết nối" in done.error


# ---------------- hết hạn ----------------
def test_approve_after_15_minutes_is_410_and_expiry_is_audited(env):
    p = env.pending()
    env.clock.advance(minutes=15, seconds=1)
    expect("PROPOSAL_EXPIRED", 410, env.svc.approve, p.id, "lead1", "lead")
    assert env.svc.get(p.id).status == "expired"
    assert env.inc.status["inc-1"] == "expired"
    actions = [(r.actor, r.action, r.outcome) for r in env.audit.records()]
    assert ("system", "proposal.expire", "ok") in actions
    assert actions[-1] == ("lead1", "proposal.approve", "blocked")


def test_approve_just_before_expiry_works(env):
    p = env.pending()
    env.clock.advance(minutes=14, seconds=59)
    assert env.svc.approve(p.id, "lead1", "lead").status == "executing"


def test_expired_can_be_resubmitted(env):
    p = env.pending()
    env.clock.advance(minutes=20)
    env.svc.expire_due()
    again = env.svc.submit(p.id, "sre2", "sre")
    assert again.status == "pending" and again.requester == "sre2"
    assert again.expires_at == env.clock.now + timedelta(minutes=15)
    assert env.last().detail["resubmit"] is True


# ---------------- reject ----------------
def test_lead_rejects_with_reason(env):
    p = env.pending()
    out = env.svc.reject(p.id, "lead1", "lead", "  scale không giải quyết leak  ")
    assert out.status == "rejected" and out.reject_reason == "scale không giải quyết leak"
    assert env.inc.status["inc-1"] == "rejected"
    assert env.last().detail["reason"] == "scale không giải quyết leak"


def test_reject_blank_reason_is_422(env):
    p = env.pending()
    expect("VALIDATION_ERROR", 422, env.svc.reject, p.id, "lead1", "lead", "   ")
    assert env.svc.get(p.id).status == "pending"


def test_sre_cannot_reject_and_cannot_reject_twice(env):
    p = env.pending()
    expect("ROLE_FORBIDDEN", 403, env.svc.reject, p.id, "sre2", "sre", "không cần")
    env.svc.reject(p.id, "lead1", "lead", "không cần")
    expect("INVALID_STATE", 409, env.svc.reject, p.id, "lead1", "lead", "không cần")
    expect("INVALID_STATE", 409, env.svc.approve, p.id, "lead1", "lead")


def test_every_call_writes_exactly_one_audit_record(env):
    calls = [
        lambda: env.svc.create("inc-1", RESTART, "sre1", "sre"),
        lambda: env.svc.create("inc-1", RESTART, "lead1", "lead"),
    ]
    p = env.svc.create("inc-1", RESTART, "sre1", "sre")
    calls += [
        lambda: env.svc.approve(p.id, "lead1", "lead"),  # chưa submit → 409
        lambda: env.svc.submit(p.id, "sre1", "sre"),
        lambda: env.svc.approve(p.id, "sre1", "sre"),  # tự duyệt
        lambda: env.svc.reject(p.id, "lead1", "lead", ""),  # thiếu lý do
        lambda: env.svc.approve(p.id, "lead1", "lead"),
    ]
    for call in calls:
        before = len(env.audit)
        try:
            call()
        except ProposalError:
            pass
        assert len(env.audit) == before + 1
    assert env.audit.verify() is None


# ---------------- G6-17: số liệu cho người duyệt có thời điểm, lý do chặn lưu trên đề xuất ----------------
def test_scale_records_current_replicas_and_rollback_has_the_number(env):
    p = env.svc.create("inc-1", SCALE, "sre1", "sre")
    current = env.ex.deployment_info("cartservice").replicas
    assert p.current_replicas == current and p.previous_replicas is None  # previous_replicas chỉ ghi lúc thực thi
    assert str(current) in p.rollback


def test_dry_run_and_blast_radius_carry_time_and_phase(env):
    p = env.svc.create("inc-1", RESTART, "sre1", "sre")
    created = env.clock()
    assert (p.dry_run.phase, p.dry_run.at) == ("create", created)
    assert p.blast_radius is not None and p.blast_radius.computed_at == created
    env.clock.advance(minutes=3)
    p = env.svc.submit(p.id, "sre1", "sre")
    assert p.blast_radius.computed_at == env.clock()  # tính lại lúc gửi duyệt
    env.clock.advance(minutes=1)
    out = env.svc.approve(p.id, "lead1", "lead")
    assert (out.dry_run.phase, out.dry_run.at) == ("recheck", env.clock())


def test_policy_recheck_failure_keeps_reason_and_marks_dry_run_not_run(env):
    p = env.pending(SCALE)
    env.svc.store.put(p.model_copy(update={"replicas": 5}))
    expect("ACTION_NOT_ALLOWED", 403, env.svc.approve, p.id, "lead1", "lead")
    rc = env.svc.get(p.id).recheck
    assert (rc.policy, rc.dry_run) == ("fail", "not_run") and rc.reason


def test_dry_run_recheck_failure_keeps_reason(env):
    p = env.pending()
    env.ex.missing.add("paymentservice")
    rc = env.svc.approve(p.id, "lead1", "lead").recheck
    assert (rc.policy, rc.dry_run) == ("pass", "fail") and rc.reason


def test_create_keeps_basis_evidence_and_diagnosis_time(env):
    at = datetime(2026, 11, 20, 1, 58, tzinfo=UTC)
    p = env.svc.create("inc-1", RESTART, "agent", None, rationale="r", evidence_ids=["m-2", "l-1", "m-2"],
                       diagnosed_at=at)
    assert p.evidence_ids == ["m-2", "l-1"] and p.diagnosed_at == at


def test_delete_pod_recheck_when_pod_gone_escalates_with_code_g6_17(env):
    """G6-17: pod chốt lúc tạo đã bị thay trước khi duyệt → escalated, dry_run.code = pod_gone, lý do nói pod hiện có."""
    p = env.pending(ProposalCreate(action="delete_pod", target="paymentservice"))
    assert p.pod == "paymentservice-fake-0"
    env.ex.select_pod = lambda target: f"{target}-fake-1"  # Deployment đã tạo pod mới
    out = env.svc.approve(p.id, "lead1", "lead")
    assert out.status == "escalated" and out.recheck.dry_run == "fail"
    assert out.dry_run.code == "pod_gone" and out.dry_run.phase == "recheck"
    assert "Pod hiện có: paymentservice-fake-1" in out.recheck.reason
    assert all(c[0] != "execute" for c in env.ex.calls)
