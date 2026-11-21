"""Nhóm B — SoD, hết hạn, trạng thái (S10–S17, SCENARIOS.md §3.B)."""

from __future__ import annotations

import pytest


async def test_s10_self_approval_is_blocked_before_role_check(env, api):
    pid = await api.pending()
    await api.approve(pid, who="sre1", status=403, code="SELF_APPROVAL_FORBIDDEN")
    await api.reject(pid, who="sre1", reason="tự từ chối", status=403, code="SELF_APPROVAL_FORBIDDEN")
    assert env.proposal(pid).status == "pending"
    assert env.ex.executed == []


async def test_s11_approve_after_15_minutes_is_410(env, api):
    pid = await api.pending()
    env.clock.advance(minutes=15)
    await api.approve(pid, status=410, code="PROPOSAL_EXPIRED")
    assert env.proposal(pid).status == "expired"
    expire = env.actions("proposal.expire")
    assert [(r.actor, r.target, r.outcome) for r in expire] == [("system", pid, "ok")]
    assert env.incident_status() == "expired"
    assert env.ex.executed == []


async def test_s11_just_before_15_minutes_still_approvable(env, api):
    pid = await api.pending()
    env.clock.advance(minutes=14, seconds=59)
    await api.approve(pid)
    assert env.ex.executed == [pid]


async def test_s12_reject_after_15_minutes_is_410(env, api):
    pid = await api.pending()
    env.clock.advance(minutes=16)
    await api.reject(pid, status=410, code="PROPOSAL_EXPIRED")
    assert env.proposal(pid).status == "expired"


async def test_s13_double_approve_executes_once(env, api):
    pid = await api.pending()
    r = await api.approve(pid)
    assert r.json()["status"] == "executing"
    await api.approve(pid, status=409, code="INVALID_STATE")
    assert env.ex.executed == [pid]
    assert env.proposal(pid).status == "executed"


async def test_s14_approve_after_reject_is_409(env, api):
    pid = await api.pending()
    await api.reject(pid, reason="restart không giải quyết leak")
    await api.approve(pid, status=409, code="INVALID_STATE")
    assert env.proposal(pid).status == "rejected"
    assert env.ex.executed == []


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "ab"}, {"reason": None}])
async def test_s15_reject_without_reason_is_422(env, api, body):
    pid = await api.pending()
    await api.act("lead1", "POST", f"/proposals/{pid}/reject", body, status=422, code="VALIDATION_ERROR")
    assert env.proposal(pid).status == "pending"


async def test_s15_whitespace_reason_is_rejected_by_service(env, api):
    """Schema đếm cả khoảng trắng (min_length=3); service strip rồi kiểm lại."""
    pid = await api.pending()
    await api.reject(pid, reason="   ", status=422, code="VALIDATION_ERROR")
    assert env.proposal(pid).status == "pending"


async def test_s16_submit_with_failed_dry_run_is_409(env, api):
    env.ex.missing.add("ghostservice")
    r = await api.create(body={"action": "rollout_restart", "target": "ghostservice"})
    assert r.json()["status"] == "draft" and r.json()["dry_run"]["ok"] is False
    pid = r.json()["id"]
    await api.act("sre1", "POST", f"/proposals/{pid}/submit", status=409, code="INVALID_STATE")
    assert env.proposal(pid).status == "draft"
    assert env.ex.executed == []


async def test_s17_create_on_resolved_incident_is_409(env, api):
    pid = await api.pending()
    await api.approve(pid)  # thực thi xong → incident resolved
    assert env.incident_status() == "resolved"
    await api.create(status=409, code="INVALID_STATE")
    assert [p.id for p in env.svc.store.all()] == [pid]
