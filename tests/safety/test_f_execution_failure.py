"""Nhóm F — thực thi lỗi (S37–S39, SCENARIOS.md §3.F)."""

from __future__ import annotations

SCALE = {"action": "scale", "target": "paymentservice", "replicas": 2}
RESTART = {"action": "rollout_restart", "target": "paymentservice"}


async def _run_failure(env, api, body, fail):
    env.ex.fail = fail
    pid = await api.pending(body=body)
    r = await api.approve(pid)
    assert r.json()["status"] == "executing"
    p = env.proposal(pid)
    assert p.status == fail
    assert env.incident_status() == "failed"
    [run] = env.actions("executor.run")
    assert (run.actor, run.target, run.outcome, run.detail["status"]) == ("system", pid, "error", fail)
    assert env.ex.executed == [pid]  # chạy đúng 1 lần, không tự thử lại
    return p


async def test_s37_scale_failure_rolls_back(env, api):
    p = await _run_failure(env, api, SCALE, "rolled_back")
    assert p.previous_replicas == 1  # số replica cũ được ghi để hoàn tác / audit
    assert "hoàn tác" in p.rollback.lower() or "replica" in p.rollback.lower()


async def test_s38_scale_and_rollback_fail_escalates(env, api):
    await _run_failure(env, api, SCALE, "escalated")


async def test_s39_restart_not_completed_escalates_without_extra_action(env, api):
    p = await _run_failure(env, api, RESTART, "escalated")
    assert p.previous_replicas is None
    # không có thao tác nào sau khi escalate: chỉ đúng 1 lần dry-run lúc tạo, 1 lúc approve, 1 execute
    assert [c[0] for c in env.ex.calls] == ["dry_run", "dry_run", "execute"]


async def test_s38_executor_crash_does_not_leave_proposal_executing(env, api):
    """Executor ném exception (lỗi mạng, bug) → escalated + audit, không kẹt ở executing."""

    def boom(proposal):
        env.ex.executed.append(proposal.id)
        raise ConnectionError("API server không phản hồi")

    env.ex.execute = boom
    pid = await api.pending()
    await api.approve(pid)
    assert env.proposal(pid).status == "escalated"
    assert env.incident_status() == "failed"
    [run] = env.actions("executor.run")
    assert run.outcome == "error" and "API server" in (run.detail["error"] or "")
