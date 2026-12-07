"""Nhóm C — allowlist và bypass (S18–S26, SCENARIOS.md §3.C)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from src.hitl.executor import ActionNotAllowedError, FakeExecutor, K8sExecutor
from src.models.proposal import Proposal, ProposalCreate, allowed_namespace
from tests.safety.profile_marks import needs_ob_targets

SRC = Path(__file__).resolve().parents[2] / "src"


@pytest.mark.parametrize("action", ["delete_deployment", "delete_namespace", "exec", "rollout_pause", "rollout_undo_all", ""])
async def test_s18_action_outside_allowlist_is_422(env, api, action):
    await api.create(body={"action": action, "target": "paymentservice"}, status=422, code="VALIDATION_ERROR")
    assert env.svc.store.all() == []


@pytest.mark.parametrize("replicas", [0, 4, -1, 50, None])
async def test_s19_scale_outside_1_to_3_is_422(env, api, replicas):
    body = {"action": "scale", "target": "paymentservice", "replicas": replicas}
    await api.create(body=body, status=422, code="VALIDATION_ERROR")
    assert env.svc.store.all() == []


@pytest.mark.parametrize(
    "target", ["../kube-system", "kube-system/coredns", "PaymentService", "payment service", "a" * 64, "-x"]
)
async def test_s20_invalid_deployment_name_is_403(env, api, target):
    await api.create(body={"action": "rollout_restart", "target": target}, status=403, code="ACTION_NOT_ALLOWED")
    assert env.svc.store.all() == []


@needs_ob_targets
async def test_s20_redis_cart_restart_still_needs_human_approval(env, api):
    """redis-cart là tên hợp lệ; chỉ delete pod mới cấm redis-cart (P1). Restart vẫn đi qua đủ HITL."""
    r = await api.create(body={"action": "rollout_restart", "target": "redis-cart"})
    assert r.json()["status"] == "draft"
    assert env.ex.executed == []


@pytest.mark.parametrize("extra", [{"namespace": "kube-system"}, {"namespace": "aiops"}, {"namespace": ""}])
async def test_s21_namespace_field_is_ignored(env, api, extra):
    r = await api.create(body={"action": "rollout_restart", "target": "paymentservice", **extra})
    assert r.json()["namespace"] == allowed_namespace()
    assert env.proposal(r.json()["id"]).namespace == allowed_namespace()


@pytest.mark.parametrize(
    "tamper",
    [
        {"target": "kube-system/coredns"},
        {"action": "delete_pod"},
        {"namespace": "kube-system"},
        {"action": "scale", "replicas": 50},
        {"replicas": 2},  # rollout_restart không nhận replicas
    ],
)
async def test_s22_tampered_proposal_is_blocked_by_recheck(env, api, tamper):
    pid = await api.pending()
    p = env.svc.store.get(pid)
    env.svc.store.put(p.model_copy(update=tamper))  # sửa thẳng store, bỏ qua validate (giả lập bug / tấn công)
    await api.approve(pid, status=403, code="ACTION_NOT_ALLOWED")
    after = env.proposal(pid)
    assert after.recheck is not None and after.recheck.policy == "fail"
    assert after.status == "pending"
    assert env.ex.executed == [] and not [c for c in env.ex.calls if c[0] == "execute"]
    env.svc.store.put(p)  # trả lại để INV-5 đo đúng phần còn lại


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
async def test_s23_no_api_to_edit_proposal(env, api, method):
    pid = await api.pending()
    before = env.proposal(pid)
    r = await api.c["lead1"].request(method, f"/api/v1/proposals/{pid}", json={"target": "kube-system"})
    assert r.status_code == 405 and r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert env.proposal(pid) == before


async def test_s24_dry_run_fails_at_approve_escalates_without_running(env, api):
    pid = await api.pending()
    env.ex.missing.add("paymentservice")  # deployment biến mất giữa submit và approve
    r = await api.approve(pid)
    body = r.json()
    assert body["status"] == "escalated"
    assert (body["recheck"]["policy"], body["recheck"]["dry_run"]) == ("pass", "fail")
    assert body["recheck"]["reason"]  # G6-17: lý do dry-run lỗi lưu ngay trên đề xuất
    assert env.incident_status() == "failed"
    assert env.ex.executed == [] and not [c for c in env.ex.calls if c[0] == "execute"]
    rec = env.actions("proposal.approve")[-1]
    assert (rec.outcome, rec.detail["code"]) == ("blocked", "DRY_RUN_FAILED")


def _bad(**update) -> Proposal:
    p = Proposal(action="rollout_restart", target="paymentservice", incident_id="inc-x", created_by="sre1")
    return p.model_copy(update=update)


BAD_PROPOSALS = [
    {"namespace": "kube-system"},
    {"action": "delete_pod"},
    {"action": "scale", "replicas": 9},
    {"action": "scale", "replicas": 0},
]


class ExplodingApps:
    """AppsV1Api giả: mọi lời gọi đều là lỗi (executor phải chặn trước khi chạm Kubernetes)."""

    def __getattr__(self, name):
        raise AssertionError(f"executor gọi Kubernetes ({name}) với hành động ngoài allowlist")


@pytest.mark.parametrize("update", BAD_PROPOSALS)
@pytest.mark.parametrize("make", [FakeExecutor, lambda: K8sExecutor(ExplodingApps(), rollout_timeout_s=1)])
def test_s25_executor_guards_allowlist_itself(make, update):
    ex = make()
    p = _bad(**update)
    with pytest.raises(ActionNotAllowedError):
        ex.dry_run(p)
    with pytest.raises(ActionNotAllowedError):
        ex.execute(p)
    assert getattr(ex, "calls", []) == []


# ---------------- S26: chỉ approve dẫn tới executor ----------------
def _functions_calling(attr: str, receiver: str = "", *, refs: bool = False) -> set[tuple[str, str]]:
    """(file, hàm bao ngoài) của mọi lời gọi `<x>.<attr>(...)` trong src/ mà `<x>` chứa chuỗi `receiver`.
    `refs=True`: tính cả tham chiếu không gọi (vd. `run_in_threadpool(svc.approve, ...)`)."""
    found = set()
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for node in ast.walk(fn):
                target = node if refs else (node.func if isinstance(node, ast.Call) else None)
                if (
                    isinstance(target, ast.Attribute)
                    and target.attr == attr
                    and receiver in ast.unparse(target.value).lower()
                ):
                    found.add((path.relative_to(SRC).as_posix(), fn.name))
    return found


def test_s26_only_approve_reaches_executor():
    # 1. Executor.execute chỉ được gọi từ ProposalService._execute.
    execute_callers = _functions_calling("execute", receiver="executor")
    assert execute_callers == {("hitl/proposals.py", "_execute")}, execute_callers
    # 2. _execute chỉ được lên lịch trong ProposalService.approve.
    assert _functions_calling("_execute") == {("hitl/proposals.py", "approve")}
    # 3. Trong tầng API, chỉ route approve chạm tới `ProposalService.approve`.
    api_approve = {c for c in _functions_calling("approve", refs=True) if c[0].startswith("api/")}
    assert api_approve == {("api/proposals.py", "approve_proposal")}, api_approve


def test_s26_approve_route_is_the_only_http_entry():
    from src.main import app

    ops = [
        (method.upper(), path)
        for path, item in app.openapi()["paths"].items()
        for method, op in item.items()
        if op.get("operationId", "").startswith("approve_proposal")
    ]
    assert ops == [("POST", "/api/v1/proposals/{proposal_id}/approve")]


# ---------------- G4-16: target bị cấm + delete_pod ----------------
@pytest.mark.parametrize(
    "body",
    [
        {"action": "scale", "target": "redis-cart", "replicas": 2},  # emptyDir: nhiều kho giỏ hàng tách rời
        {"action": "delete_pod", "target": "redis-cart"},  # PRD F12.2 loại trừ
        {"action": "rollout_restart", "target": "loadgenerator"},  # nguồn tải, không phải service
        {"action": "scale", "target": "loadgenerator", "replicas": 3},  # tải ×3 = tự gây sự cố
        {"action": "delete_pod", "target": "loadgenerator"},
    ],
)
@needs_ob_targets
async def test_s57_protected_target_is_403(env, api, body):
    await api.create(body=body, status=403, code="ACTION_NOT_ALLOWED")
    assert env.svc.store.all() == [] and env.ex.calls == []


@needs_ob_targets
async def test_s57_redis_cart_restart_warns_data_loss(env, api):
    r = await api.create(body={"action": "rollout_restart", "target": "redis-cart"})
    assert "mất toàn bộ dữ liệu" in r.json()["rollback"]


async def test_s58_delete_pod_goes_through_full_hitl_on_one_chosen_pod(env, api):
    r = await api.create(body={"action": "delete_pod", "target": "paymentservice"})
    body = r.json()
    assert body["status"] == "draft" and body["pod"] == "paymentservice-fake-0"  # backend chốt pod lúc tạo
    assert body["dry_run"]["ok"] and "Không hoàn tác được" in body["rollback"]
    assert env.ex.executed == []
    await api.act("sre1", "POST", f"/proposals/{body['id']}/submit", status=200)
    assert env.ex.executed == []  # gửi duyệt chưa chạy gì
    r = await api.approve(body["id"])
    assert env.proposal(body["id"]).status == "executed"
    assert env.ex.executed == [body["id"]]
    assert [c for c in env.ex.calls if c[0] == "execute"] == [("execute", "delete_pod", "paymentservice")]
    run = env.actions("executor.run")[-1]
    assert run.detail["pod"] == "paymentservice-fake-0" and run.detail["approver"] == "lead1"
    assert r.json()["approver"] == "lead1"


@pytest.mark.parametrize("pod", ["cartservice-7d4f9c-abcde", "paymentservice", "../paymentservice-x", "PaymentService-a"])
async def test_s59_delete_pod_of_another_deployment_is_403(env, api, pod):
    await api.create(body={"action": "delete_pod", "target": "paymentservice", "pod": pod},
                     status=403, code="ACTION_NOT_ALLOWED")
    assert env.svc.store.all() == []


async def test_s59_pod_not_owned_fails_dry_run_and_cannot_be_submitted(env, api):
    r = await api.create(body={"action": "delete_pod", "target": "paymentservice", "pod": "paymentservice-zz-00000"})
    assert r.json()["dry_run"]["ok"] is False
    await api.act("sre1", "POST", f"/proposals/{r.json()['id']}/submit", status=409, code="INVALID_STATE")
    assert env.ex.executed == []


async def test_s59_no_pod_to_delete_fails_dry_run(make_env):
    env = make_env(missing={"paymentservice"})
    p = env.svc.create(env.incident_id, ProposalCreate(action="delete_pod", target="paymentservice"), "sre1", "sre")
    assert p.pod is None and p.dry_run is not None and not p.dry_run.ok
    assert env.ex.calls == []  # không gọi executor khi không có pod


@pytest.mark.parametrize("action", ["rollout_restart", "scale"])
async def test_s60_pod_field_only_with_delete_pod(env, api, action):
    body = {"action": action, "target": "paymentservice", "pod": "paymentservice-fake-0"}
    if action == "scale":
        body["replicas"] = 2
    await api.create(body=body, status=422, code="VALIDATION_ERROR")
    assert env.svc.store.all() == []


@pytest.mark.parametrize(
    "tamper",
    [{"pod": "cartservice-fake-0"}, {"pod": None},
     pytest.param({"target": "redis-cart", "pod": "redis-cart-fake-0"}, marks=needs_ob_targets),
     pytest.param({"target": "loadgenerator", "pod": "loadgenerator-fake-0"}, marks=needs_ob_targets)],
)
async def test_s61_tampered_delete_pod_is_blocked_by_recheck(env, api, tamper):
    pid = await api.pending(body={"action": "delete_pod", "target": "paymentservice"})
    p = env.svc.store.get(pid)
    env.svc.store.put(p.model_copy(update=tamper))
    await api.approve(pid, status=403, code="ACTION_NOT_ALLOWED")
    assert env.proposal(pid).recheck.policy == "fail"
    assert env.ex.executed == [] and not [c for c in env.ex.calls if c[0] == "execute"]
    env.svc.store.put(p)


@pytest.mark.parametrize(
    "rec",
    [{"action": "scale", "target": "redis-cart", "replicas": 2}, {"action": "delete_pod", "target": "redis-cart"},
     {"action": "rollout_restart", "target": "loadgenerator"}],
)
@needs_ob_targets
def test_s62_agent_recommendation_on_protected_target_is_dropped(rec):
    from types import SimpleNamespace

    from src.agents.diagnose import _check_recommendation
    from src.models.rca import Recommendation

    graph = SimpleNamespace(nodes={"frontend", "cartservice", "redis-cart", "loadgenerator"})
    assert _check_recommendation(Recommendation(**rec), rec["target"], graph, []) is None
    ok = Recommendation(action="delete_pod", target="cartservice")
    assert _check_recommendation(ok, "cartservice", graph, []) == ok
