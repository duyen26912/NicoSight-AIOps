"""G5-27: executor `rollout_undo` — chốt revision trước, JSON patch có op `test` (TOCTOU nguyên tử), chỉ đụng
`spec.template`, rollout lỗi → áp lại template trước undo (rollback của rollback) → lỗi tiếp → escalate.

Không cần cluster: AppsV1Api giả mô phỏng op `test` của JSON patch như API server (422 khi revision lệch).
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest
from kubernetes import client

from src.hitl.dry_run import POD_TEMPLATE_HASH, REVISION, undo_patch, undo_template
from src.hitl.executor import JSON_PATCH, ActionNotAllowedError, FakeExecutor, K8sExecutor, _to_dict, guard
from src.hitl.rollback import rollback_plan
from src.models.proposal import Proposal

DEP = "productcatalogservice"


class FakeApiError(Exception):
    def __init__(self, status: int, reason: str = ""):
        super().__init__(f"({status}) {reason}")
        self.status, self.reason, self.body = status, reason, ""


def template(env: dict[str, str], hash_: str | None = None):
    """Pod template thật của kubernetes client (như ReplicaSet API server trả về)."""
    labels = {"app": DEP} | ({POD_TEMPLATE_HASH: hash_} if hash_ else {})
    return client.V1PodTemplateSpec(
        metadata=client.V1ObjectMeta(labels=labels),
        spec=client.V1PodSpec(containers=[client.V1Container(
            name="server", image="pc:v0.10.7", env=[client.V1EnvVar(name=k, value=v) for k, v in env.items()])]))


def rs(name: str, rev: int, tmpl: dict, owner: str = DEP):
    return SimpleNamespace(
        metadata=SimpleNamespace(name=name, annotations={REVISION: str(rev)},
                                 owner_references=[SimpleNamespace(kind="Deployment", name=owner, controller=True)]),
        spec=SimpleNamespace(template=tmpl))


GOOD = template({"PORT": "3550"}, "aaa")
BAD = template({"PORT": "3550", "EXTRA_LATENCY": "400ms"}, "bbb")


class FakeApps:
    """Deployment ở revision `rev` (template BAD), RS rev-1 (GOOD) + rev (BAD). Rollout xong / lỗi theo `rollout`."""

    def __init__(self, rev=3, *, replica_sets=None, rollout=("ok",), patch_error=None):
        self.rev = rev
        self.template = undo_template(_to_dict(BAD))
        self.replica_sets = replica_sets if replica_sets is not None else [
            rs("pc-aaa", rev - 1, GOOD), rs("pc-bbb", rev, BAD), rs("pc-old", rev - 2, GOOD)]
        self.rollout = list(rollout)
        self.patch_error = patch_error
        self.patches: list[tuple[list, str | None, str | None]] = []  # (body, content_type, dry_run)
        self.generation = 1

    def read_namespaced_deployment(self, name, ns):
        status = self.rollout.pop(0) if len(self.rollout) > 1 else self.rollout[0]
        conds = [SimpleNamespace(type="Progressing", reason="ProgressDeadlineExceeded", message="x")] \
            if status == "fail" else []
        return SimpleNamespace(
            metadata=SimpleNamespace(name=name, annotations={REVISION: str(self.rev)}, generation=self.generation),
            spec=SimpleNamespace(selector=SimpleNamespace(match_labels={"app": DEP}), replicas=1,
                                 template=copy.deepcopy(self.template)),
            status=SimpleNamespace(conditions=conds, observed_generation=self.generation,
                                   updated_replicas=1, replicas=1, available_replicas=1))

    def list_namespaced_replica_set(self, ns, label_selector=None):
        return SimpleNamespace(items=self.replica_sets)

    def patch_namespaced_deployment(self, name, ns, body, _content_type=None, dry_run=None):
        self.patches.append((copy.deepcopy(body), _content_type, dry_run))
        if self.patch_error and dry_run is None:
            raise self.patch_error
        for op in body:
            if op["op"] == "test" and op["value"] != str(self.rev):
                raise FakeApiError(422, "test failed")
        if dry_run is None:
            [repl] = [op for op in body if op["op"] == "replace"]
            self.template = copy.deepcopy(repl["value"])
            self.rev += 1
            self.generation += 1

    def patch_namespaced_deployment_scale(self, *a, **kw):
        raise AssertionError("rollout_undo không bao giờ scale")


def ex(apps) -> K8sExecutor:
    return K8sExecutor(apps=apps, core=SimpleNamespace(), rollout_timeout_s=10, sleep=lambda s: None,
                       clock=iter(range(10_000)).__next__)


def undo(from_revision=3, revision=2, target=DEP) -> Proposal:
    return Proposal(incident_id="inc-1", action="rollout_undo", target=target, created_by="agent",
                    from_revision=from_revision, revision=revision)


# ---------------- chốt revision ----------------
def test_undo_plan_pins_previous_revision_and_diff_names_only():
    plan = ex(FakeApps()).undo_plan(DEP)
    assert (plan.from_revision, plan.revision) == (3, 2)
    assert "-EXTRA_LATENCY" in plan.diff and "400ms" not in plan.diff  # chỉ tên biến, không giá trị


def test_undo_plan_none_without_previous_revision_or_foreign_rs():
    assert ex(FakeApps(rev=1, replica_sets=[rs("pc-bbb", 1, BAD)])).undo_plan(DEP) is None
    # RS revision trước nhưng thuộc Deployment khác: không tính
    foreign = [rs("x-aaa", 2, GOOD, owner="frontend"), rs("pc-bbb", 3, BAD)]
    assert ex(FakeApps(replica_sets=foreign)).undo_plan(DEP) is None


# ---------------- patch ----------------
def test_undo_template_drops_pod_template_hash_only():
    good = _to_dict(GOOD)
    t = undo_template(good)
    assert POD_TEMPLATE_HASH not in t["metadata"]["labels"] and t["metadata"]["labels"]["app"] == DEP
    assert good["metadata"]["labels"][POD_TEMPLATE_HASH] == "aaa"  # không sửa object gốc
    assert t["spec"] == good["spec"]


def test_undo_patch_tests_revision_then_replaces_only_template():
    test, repl = undo_patch({"x": 1}, 7)
    assert test == {"op": "test", "path": "/metadata/annotations/deployment.kubernetes.io~1revision", "value": "7"}
    assert repl == {"op": "replace", "path": "/spec/template", "value": {"x": 1}}


def test_dry_run_uses_json_patch_dry_run_all():
    apps = FakeApps()
    r = ex(apps).dry_run(undo())
    assert r.ok and "revision 3 → 2" in r.output
    [(body, ctype, dry)] = apps.patches
    assert ctype == JSON_PATCH and dry == "All"
    assert {op["path"] for op in body} == {"/metadata/annotations/deployment.kubernetes.io~1revision", "/spec/template"}
    assert apps.rev == 3  # dry-run không đổi gì


# ---------------- thực thi ----------------
def test_execute_restores_previous_template():
    apps = FakeApps()
    r = ex(apps).execute(undo())
    assert r.status == "executed", r.output
    envs = [e["name"] for e in apps.template["spec"]["containers"][0]["env"]]
    assert envs == ["PORT"] and POD_TEMPLATE_HASH not in apps.template["metadata"]["labels"]
    assert [p[2] for p in apps.patches] == ["All", None]  # dry-run lại ngay trước khi chạy (TOCTOU) rồi chạy thật


@pytest.mark.parametrize("pinned", [(2, 1), (4, 3)])
def test_stale_revision_is_not_executed(pinned):
    """Deployment đã đổi revision sau khi chốt (deploy khác, chaos tự gỡ): không patch gì, escalate."""
    apps = FakeApps()
    e = ex(apps)
    assert not e.dry_run(undo(*pinned)).ok
    r = e.execute(undo(*pinned))
    assert r.status == "escalated" and "revision" in r.output
    assert apps.patches == [] and apps.rev == 3


def test_target_revision_must_be_the_immediately_previous_one():
    apps = FakeApps()
    r = ex(apps).execute(undo(3, 1))  # revision 1 còn RS nhưng không phải revision ngay trước
    assert r.status == "escalated" and apps.patches == []


def test_json_patch_test_op_blocks_race_between_read_and_patch():
    """Ai đó đổi revision giữa lúc executor đọc và lúc patch: op `test` của API server trả 422, không đổi gì."""
    apps = FakeApps()
    e = ex(apps)
    real_read = apps.read_namespaced_deployment

    def read_then_race(name, ns):
        d = real_read(name, ns)
        apps.rev = 9  # đổi ngay sau khi đọc
        return d

    apps.read_namespaced_deployment = read_then_race
    r = e.execute(undo())
    assert r.status == "escalated"
    assert all(p[2] == "All" for p in apps.patches)  # không patch thật nào được chấp nhận


def test_rollout_failure_reapplies_previous_template():
    apps = FakeApps(rollout=("ok", "fail", "ok"))
    r = ex(apps).execute(undo())
    assert r.status == "rolled_back", r.output
    envs = {e["name"] for e in apps.template["spec"]["containers"][0]["env"]}
    assert envs == {"PORT", "EXTRA_LATENCY"}  # về đúng template đang chạy trước undo
    back = apps.patches[-1]
    assert back[1] == JSON_PATCH and back[2] is None and [op["op"] for op in back[0]] == ["replace"]


def test_rollout_and_rollback_failure_escalates():
    apps = FakeApps(rollout=("ok", "fail", "fail"))
    r = ex(apps).execute(undo())
    assert r.status == "escalated" and "Cần người xử lý" in r.output


def test_patch_error_escalates_without_change():
    apps = FakeApps(patch_error=FakeApiError(403, "Forbidden"))
    r = ex(apps).execute(undo())
    assert r.status == "escalated" and "RBAC" in r.output and apps.rev == 3


# ---------------- guard / fake / rollback plan ----------------
@pytest.mark.parametrize("pin", [(None, None), (3, None), (None, 2), (2, 2), (2, 3), (0, -1)])
def test_guard_requires_pinned_backwards_revision(pin):
    p = undo(*pin)
    with pytest.raises(ActionNotAllowedError):
        guard(p)


def test_guard_rejects_revision_on_other_actions():
    p = Proposal(incident_id="i", action="rollout_restart", target=DEP, created_by="sre1", from_revision=3, revision=2)
    with pytest.raises(ActionNotAllowedError):
        guard(p)


def test_guard_rejects_protected_target():
    with pytest.raises(ActionNotAllowedError):
        guard(undo(target="loadgenerator"))


def test_fake_executor_tracks_revisions():
    f = FakeExecutor()
    plan = f.undo_plan(DEP)
    p = undo(plan.from_revision, plan.revision)
    assert f.dry_run(p).ok
    assert f.execute(p).status == "executed"
    assert not f.dry_run(p).ok  # revision đã đổi: đề xuất cũ không chạy lại được
    assert f.undo_plan(DEP).from_revision == plan.from_revision + 1


def test_rollback_plan_mentions_previous_revision_and_stateful_warning():
    assert "revision 3" in rollback_plan("rollout_undo", DEP, from_revision=3)
    assert "CẢNH BÁO" in rollback_plan("rollout_undo", "redis-cart", from_revision=3)
