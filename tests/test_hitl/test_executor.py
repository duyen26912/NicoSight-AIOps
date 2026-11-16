"""MVP-07: executor — dry-run, restart / scale, theo dõi rollout, rollback, allowlist. Không cần cluster."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.hitl.dry_run import RESTARTED_AT
from src.hitl.executor import (
    ActionNotAllowedError,
    FakeExecutor,
    K8sExecutor,
    get_executor,
    guard,
    rollout_state,
)
from src.hitl.rollback import rollback_plan
from src.models.proposal import Proposal


class FakeApiError(Exception):  # cùng thuộc tính status/reason/body như kubernetes.client.ApiException
    def __init__(self, status: int, reason: str = "", body: str = ""):
        super().__init__(f"({status}) {reason}")
        self.status, self.reason, self.body = status, reason, body


def dep(gen=2, observed=2, spec=1, updated=1, total=1, available=1, deadline=False):
    conds = [SimpleNamespace(type="Progressing", reason="ProgressDeadlineExceeded", message="quá hạn")] if deadline else []
    return SimpleNamespace(
        metadata=SimpleNamespace(generation=gen),
        spec=SimpleNamespace(replicas=spec),
        status=SimpleNamespace(observed_generation=observed, updated_replicas=updated, replicas=total,
                               available_replicas=available, conditions=conds),
    )


class FakeApps:
    """AppsV1Api giả: ghi lại mọi patch; `states` là chuỗi Deployment trả về khi đọc trạng thái rollout."""

    def __init__(self, states=None, replicas=1, missing=False, forbid_real=False, fail_rollback=False):
        self.patches: list[tuple[str, str, str, dict, str | None]] = []
        self.states = list(states or [dep()])
        self.replicas = replicas
        self.missing = missing
        self.forbid_real = forbid_real
        self.fail_rollback = fail_rollback

    def _check(self, name, ns, dry_run):
        if self.missing:
            raise FakeApiError(404, "Not Found")
        if self.forbid_real and dry_run is None:
            raise FakeApiError(403, "Forbidden")

    def patch_namespaced_deployment(self, name, ns, body, dry_run=None):
        self._check(name, ns, dry_run)
        self.patches.append(("deployment", name, ns, body, dry_run))

    def patch_namespaced_deployment_scale(self, name, ns, body, dry_run=None):
        self._check(name, ns, dry_run)
        is_rollback = dry_run is None and any(p[0] == "scale" and p[4] is None for p in self.patches)
        if is_rollback and self.fail_rollback:
            raise FakeApiError(500, "Internal")
        self.patches.append(("scale", name, ns, body, dry_run))

    def read_namespaced_deployment_scale(self, name, ns):
        self._check(name, ns, "All")
        return SimpleNamespace(spec=SimpleNamespace(replicas=self.replicas))

    def read_namespaced_deployment(self, name, ns):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def make(apps, timeout=10.0):
    clock = Clock()
    return K8sExecutor(apps, rollout_timeout_s=timeout, poll_s=2.0, sleep=clock.sleep, clock=clock)


def restart(target="paymentservice"):
    return Proposal(incident_id="inc-1", action="rollout_restart", target=target, created_by="agent")


def scale(n=2, target="productcatalogservice"):
    return Proposal(incident_id="inc-1", action="scale", target=target, replicas=n, created_by="sre1")


# ---------------- dry-run ----------------
def test_dry_run_sends_same_patch_with_dry_run_all_and_changes_nothing():
    apps = FakeApps()
    res = make(apps).dry_run(restart())
    assert res.ok and "server dry run" in res.output
    [(kind, name, ns, body, dry)] = apps.patches
    assert (kind, name, ns, dry) == ("deployment", "paymentservice", "boutique", "All")
    assert RESTARTED_AT in body["spec"]["template"]["metadata"]["annotations"]


def test_dry_run_reports_missing_deployment():
    res = make(FakeApps(missing=True)).dry_run(restart("khong-co"))
    assert not res.ok and "không tồn tại" in res.output


# ---------------- restart ----------------
def test_restart_rechecks_then_patches_and_waits_for_rollout():
    apps = FakeApps(states=[dep(gen=3, observed=2), dep(gen=3, observed=3, total=2, updated=1), dep(gen=3, observed=3)])
    res = make(apps).execute(restart())
    assert res.status == "executed" and "rollout xong" in res.output
    assert [p[4] for p in apps.patches] == ["All", None]  # dry-run lại ngay trước khi chạy thật


def test_restart_that_never_becomes_ready_escalates_without_rollback():
    apps = FakeApps(states=[dep(available=0)])
    res = make(apps, timeout=6).execute(restart())
    assert res.status == "escalated" and "quá 6s" in res.output
    assert len(apps.patches) == 2  # không có patch hoàn tác nào


def test_progress_deadline_exceeded_fails_fast():
    apps = FakeApps(states=[dep(deadline=True)])
    res = make(apps, timeout=1000).execute(restart())
    assert res.status == "escalated" and "ProgressDeadlineExceeded" in res.output


def test_rbac_denial_on_real_patch_escalates_and_changes_nothing():
    res = make(FakeApps(forbid_real=True)).execute(restart())
    assert res.status == "escalated" and "RBAC" in res.output


# ---------------- scale ----------------
def test_scale_records_previous_replicas():
    apps = FakeApps(replicas=1, states=[dep(spec=2, updated=2, total=2, available=2)])
    res = make(apps).execute(scale(2))
    assert res.status == "executed" and res.previous_replicas == 1 and "1 → 2" in res.output
    assert apps.patches[-1][3] == {"spec": {"replicas": 2}} and apps.patches[-1][4] is None


def test_failed_scale_rolls_back_to_previous_replicas():
    # lần theo dõi đầu: pod mới không available tới hết hạn; sau hoàn tác: ổn định với 1 replica
    apps = FakeApps(replicas=1, states=[dep(spec=3, updated=3, total=3, available=1)] * 4 + [dep()])
    res = make(apps, timeout=6).execute(scale(3))
    assert res.status == "rolled_back" and res.previous_replicas == 1
    assert apps.patches[-1][3] == {"spec": {"replicas": 1}}


def test_failed_rollback_escalates():
    apps = FakeApps(replicas=1, states=[dep(spec=3, updated=3, total=3, available=1)], fail_rollback=True)
    res = make(apps, timeout=4).execute(scale(3))
    assert res.status == "escalated" and "hoàn tác về 1 cũng lỗi" in res.output


# ---------------- allowlist ----------------
@pytest.mark.parametrize(
    "update",
    [{"namespace": "kube-system"}, {"action": "delete_pod"}, {"action": "scale", "replicas": 5}],
)
def test_guard_blocks_out_of_allowlist_even_if_model_was_bypassed(update):
    p = restart().model_copy(update=update)  # model_copy không validate: giả lập dữ liệu bị sửa ngoài luồng
    apps = FakeApps()
    with pytest.raises(ActionNotAllowedError):
        make(apps).execute(p)
    with pytest.raises(ActionNotAllowedError):
        guard(p)
    assert apps.patches == []


# ---------------- rollout_state / rollback plan / fake ----------------
def test_rollout_state_matches_kubectl_rollout_status():
    assert rollout_state(dep())[0]
    assert not rollout_state(dep(gen=3, observed=2))[0]
    assert "replica cũ" in rollout_state(dep(total=2))[1]
    assert rollout_state(dep(deadline=True))[2]


def test_rollback_plan_text():
    assert "Không cần hoàn tác" in rollback_plan("rollout_restart", "paymentservice")
    assert "về 1 replica" in rollback_plan("scale", "productcatalogservice", 1)


def test_fake_executor_for_mvp06():
    ex = FakeExecutor()
    assert ex.dry_run(scale(2)).ok
    assert ex.execute(scale(2)).previous_replicas == 1
    assert ex.execute(scale(3)).previous_replicas == 2
    assert FakeExecutor(fail="rolled_back").execute(restart()).status == "rolled_back"
    assert not FakeExecutor(missing={"x"}).dry_run(restart("x")).ok


def test_default_executor_is_fake():
    get_executor.cache_clear()
    assert isinstance(get_executor(), FakeExecutor)
