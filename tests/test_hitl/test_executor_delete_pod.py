"""G4-16: executor `delete_pod` — chọn pod, kiểm owner pod → ReplicaSet → Deployment, precondition UID, chờ pod thay thế.

Không cần cluster: AppsV1Api / CoreV1Api giả, đồng hồ giả.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.hitl.executor import ActionNotAllowedError, K8sExecutor, guard
from src.hitl.rollback import rollback_plan
from src.models.proposal import Proposal

T0 = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)


class FakeApiError(Exception):
    def __init__(self, status: int, reason: str = ""):
        super().__init__(f"({status}) {reason}")
        self.status, self.reason, self.body = status, reason, ""


def owner(kind, name, controller=True):
    return SimpleNamespace(kind=kind, name=name, controller=controller)


def pod(name, uid, *, rs="paymentservice-7d4f9c", ready=True, restarts=0, age_min=60, deleting=False):
    return SimpleNamespace(
        metadata=SimpleNamespace(
            name=name, uid=uid, owner_references=[owner("ReplicaSet", rs)] if rs else [],
            creation_timestamp=T0 - timedelta(minutes=age_min), deletion_timestamp=T0 if deleting else None,
        ),
        status=SimpleNamespace(
            conditions=[SimpleNamespace(type="Ready", status="True" if ready else "False")],
            container_statuses=[SimpleNamespace(restart_count=restarts)],
        ),
    )


def rs(name, deployment):
    return SimpleNamespace(metadata=SimpleNamespace(name=name, owner_references=[owner("Deployment", deployment)]))


class FakeApps:
    def __init__(self, replicas=1, replica_sets=None):
        self.replicas = replicas
        self.replica_sets = replica_sets if replica_sets is not None else [rs("paymentservice-7d4f9c", "paymentservice")]
        self.patches: list = []

    def read_namespaced_deployment(self, name, ns):
        return SimpleNamespace(spec=SimpleNamespace(selector=SimpleNamespace(match_labels={"app": name})))

    def list_namespaced_replica_set(self, ns, label_selector=None):
        return SimpleNamespace(items=self.replica_sets)

    def read_namespaced_deployment_scale(self, name, ns):
        return SimpleNamespace(spec=SimpleNamespace(replicas=self.replicas))

    def patch_namespaced_deployment(self, *a, **kw):  # delete_pod không bao giờ được patch Deployment
        self.patches.append(a)

    patch_namespaced_deployment_scale = patch_namespaced_deployment


class FakeCore:
    """`timeline`: danh sách pod trả về ở mỗi lần list (lần cuối lặp lại)."""

    def __init__(self, timeline, *, delete_error=None):
        self.timeline = list(timeline)
        self.deletes: list[tuple[str, str, str | None, str | None]] = []  # (name, ns, uid precondition, dry_run)
        self.delete_error = delete_error
        self.selectors: list[str] = []

    def list_namespaced_pod(self, ns, label_selector=None):
        self.selectors.append(label_selector)
        items = self.timeline.pop(0) if len(self.timeline) > 1 else self.timeline[0]
        return SimpleNamespace(items=items)

    def delete_namespaced_pod(self, name, ns, body=None, dry_run=None):
        if self.delete_error and dry_run is None:
            raise self.delete_error
        self.deletes.append((name, ns, body.preconditions.uid, dry_run))


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def make(apps, core, timeout=10):
    c = Clock()
    return K8sExecutor(apps, core, rollout_timeout_s=timeout, poll_s=2, sleep=c.sleep, clock=c)


def delete_pod(pod_name="paymentservice-7d4f9c-aaaaa", target="paymentservice"):
    return Proposal(action="delete_pod", target=target, pod=pod_name, incident_id="inc-1", created_by="sre1")


OLD = pod("paymentservice-7d4f9c-aaaaa", "uid-old")
NEW_PENDING = pod("paymentservice-7d4f9c-bbbbb", "uid-new", ready=False, age_min=0)
NEW_READY = pod("paymentservice-7d4f9c-bbbbb", "uid-new", age_min=0)


# ---------------- chọn pod ----------------
def test_select_pod_prefers_not_ready_then_most_restarts_then_oldest():
    pods = [
        pod("paymentservice-7d4f9c-young", "u1", age_min=5),
        pod("paymentservice-7d4f9c-old", "u2", age_min=500),
        pod("paymentservice-7d4f9c-crashy", "u3", restarts=7),
        pod("paymentservice-7d4f9c-notready", "u4", ready=False),
        pod("paymentservice-7d4f9c-dying", "u5", ready=False, restarts=99, deleting=True),  # đang dừng: bỏ qua
        pod("paymentservice-other-x", "u6", rs="cartservice-abc"),  # RS của Deployment khác: bỏ qua
    ]
    ex = make(FakeApps(), FakeCore([pods]))
    assert ex.select_pod("paymentservice") == "paymentservice-7d4f9c-notready"
    assert ex.core.selectors == ["app=paymentservice"]
    ex = make(FakeApps(), FakeCore([pods[:3]]))
    assert ex.select_pod("paymentservice") == "paymentservice-7d4f9c-crashy"
    ex = make(FakeApps(), FakeCore([pods[:2]]))
    assert ex.select_pod("paymentservice") == "paymentservice-7d4f9c-old"


def test_select_pod_none_when_no_owned_pod_or_api_error():
    assert make(FakeApps(), FakeCore([[]])).select_pod("paymentservice") is None

    class Broken(FakeCore):
        def list_namespaced_pod(self, *a, **kw):
            raise FakeApiError(403, "Forbidden")

    assert make(FakeApps(), Broken([[]])).select_pod("paymentservice") is None


# ---------------- dry-run ----------------
def test_dry_run_checks_owner_and_sends_uid_precondition():
    core = FakeCore([[OLD]])
    res = make(FakeApps(), core).dry_run(delete_pod())
    assert res.ok and "server dry run" in res.output
    assert core.deletes == [("paymentservice-7d4f9c-aaaaa", "boutique", "uid-old", "All")]


@pytest.mark.parametrize(
    "replica_sets, pods",
    [
        ([rs("paymentservice-7d4f9c", "cartservice")], [OLD]),  # RS thuộc Deployment khác
        (None, [pod("paymentservice-7d4f9c-aaaaa", "u", rs=None)]),  # pod không có owner (pod trần)
        (None, [pod("paymentservice-7d4f9c-zzzzz", "u")]),  # pod đã biến mất
    ],
)
def test_dry_run_fails_without_deleting_when_pod_not_owned_by_target(replica_sets, pods):
    core = FakeCore([pods])
    res = make(FakeApps(replica_sets=replica_sets), core).dry_run(delete_pod())
    assert not res.ok and "không còn trong deployment paymentservice" in res.output
    assert res.code == "pod_gone"  # G6-17: UI gợi ý tạo đề xuất mới
    assert "Pod hiện có:" in res.output
    assert core.deletes == []


# ---------------- thực thi ----------------
def test_execute_deletes_once_then_waits_for_replacement_ready():
    apps = FakeApps()
    core = FakeCore([[OLD], [OLD], [NEW_PENDING], [NEW_PENDING], [NEW_READY]])
    res = make(apps, core).execute(delete_pod())
    assert res.status == "executed" and "pod thay thế đã Ready, 1/1" in res.output
    real = [d for d in core.deletes if d[3] is None]
    assert real == [("paymentservice-7d4f9c-aaaaa", "boutique", "uid-old", None)]  # đúng 1 pod, đúng UID
    assert core.deletes[0][3] == "All"  # dry-run lại ngay trước khi xoá
    assert apps.patches == []


def test_old_pod_still_ready_while_terminating_does_not_count():
    old_terminating = pod("paymentservice-7d4f9c-aaaaa", "uid-old", deleting=True)
    core = FakeCore([[OLD], [OLD], [old_terminating]])
    res = make(FakeApps(), core, timeout=6).execute(delete_pod())
    assert res.status == "escalated" and "0/1 pod Ready" in res.output


def test_execute_escalates_when_replacement_never_ready():
    core = FakeCore([[OLD], [OLD], [NEW_PENDING]])
    res = make(FakeApps(), core, timeout=6).execute(delete_pod())
    assert res.status == "escalated" and "quá 6s" in res.output and "Cần người xử lý" in res.output
    assert len([d for d in core.deletes if d[3] is None]) == 1  # không xoá thêm pod nào để "chữa"


def test_execute_escalates_without_delete_when_pod_was_replaced_before_approve():
    core = FakeCore([[NEW_READY]])  # pod đã duyệt không còn (bị thay) lúc thực thi
    res = make(FakeApps(), core).execute(delete_pod())
    assert res.status == "escalated" and core.deletes == []


def test_uid_precondition_conflict_is_reported():
    core = FakeCore([[OLD]], delete_error=FakeApiError(409, "Conflict"))
    res = make(FakeApps(), core).execute(delete_pod())
    assert res.status == "escalated" and "UID đổi" in res.output


# ---------------- allowlist ở tầng executor ----------------
@pytest.mark.parametrize(
    "update",
    [{"pod": None}, {"target": "redis-cart", "pod": "redis-cart-1-a"}, {"target": "loadgenerator", "pod": "loadgenerator-1-a"},
     {"action": "rollout_restart"}],  # rollout_restart kèm pod
)
def test_guard_blocks_bad_delete_pod_before_touching_kubernetes(update):
    p = delete_pod().model_copy(update=update)
    core = FakeCore([[OLD]])
    with pytest.raises(ActionNotAllowedError):
        guard(p)
    with pytest.raises(ActionNotAllowedError):
        make(FakeApps(), core).execute(p)
    assert core.deletes == [] and core.selectors == []


def test_rollback_plan_for_delete_pod_names_the_pod():
    plan = rollback_plan("delete_pod", "paymentservice", pod="paymentservice-7d4f9c-aaaaa")
    assert "paymentservice-7d4f9c-aaaaa" in plan and "Không hoàn tác được" in plan


def test_error_code_only_for_delete_pod_g6_17():
    """G6-17: 404 / 409 khi xoá pod → mã pod_gone / pod_replaced; hành động khác không có mã."""
    from types import SimpleNamespace

    from src.hitl.executor import _error_code

    e404, e409 = SimpleNamespace(status=404), SimpleNamespace(status=409)
    assert _error_code(e404, delete_pod()) == "pod_gone"
    assert _error_code(e409, delete_pod()) == "pod_replaced"
    restart = delete_pod().model_copy(update={"action": "rollout_restart", "pod": None})
    assert _error_code(e404, restart) is None
