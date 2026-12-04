"""Track B nhóm U (G5-26.3, S108): kịch bản deploy lỗi của nút F10 đổi một Deployment thật.

Bề mặt mới: `chaos-injector` được patch Deployment. Kiểm: chỉ đúng Deployment / biến env trong `DEPLOY_FAULTS`, không
tạo object Chaos Mesh, không chữ "chaos" trong thay đổi, cùng khoá 1 sự cố / cooldown / reset chỉ Team Lead với 7 kịch
bản cũ, tự hoàn tác sau 10 phút với actor `system` và ghi chú "không phải nguyên nhân", audit đủ.
"""

from __future__ import annotations

import json

import yaml

from src.services.chaos import (
    ANN_CHANGE_ACTOR,
    ANN_CHANGE_NOTE,
    DEPLOY_FAULTS,
    FAULT_LABELS,
)
from tests.safety.profile_marks import needs_chaos
from tests.safety.test_g_webhook_chaos import env_user

BAD = "productcatalog-bad-deploy"
FAULT = DEPLOY_FAULTS[BAD]


def _apps(env):
    return env.chaos._apps


def _env(env) -> dict[str, str]:
    [c] = _apps(env).objects[FAULT.deployment]["spec"]["template"]["spec"]["containers"]
    return {e["name"]: e["value"] for e in c["env"]}


@needs_chaos
async def test_s108_bad_deploy_touches_only_its_deployment_and_env(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": BAD}, status=202)
    assert env.chaos_api.objects == {}  # không object chaos-mesh.org nào
    assert {name for name, _ in _apps(env).patches} == {FAULT.deployment}
    inject = _apps(env).patches[0][1]
    assert set(inject) == {"metadata", "spec"}
    assert set(inject["metadata"]["labels"]) == set(FAULT_LABELS)
    assert set(inject["metadata"]["annotations"]) == {ANN_CHANGE_ACTOR, ANN_CHANGE_NOTE}
    [c] = inject["spec"]["template"]["spec"]["containers"]
    assert c["name"] == FAULT.container and [e["name"] for e in c["env"]] == list(FAULT.env)
    assert "chaos" not in json.dumps(inject).lower()
    assert _env(env) == {"PORT": "3550", **FAULT.env}  # biến cũ giữ nguyên
    assert [r for r in env.audit.records() if r.action == "chaos.inject"][-1].outcome == "ok"


@needs_chaos
async def test_s108_shares_lock_cooldown_and_reset_rules(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": BAD}, status=202)
    await api.act("sre2", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=409, code="CHAOS_ALREADY_RUNNING")
    await api.act("sre2", "POST", "/chaos/reset", status=403, code="ROLE_FORBIDDEN")
    assert FAULT.env.keys() <= _env(env).keys()
    await api.act("lead1", "POST", "/chaos/reset", status=200)
    assert _env(env) == {"PORT": "3550"}
    await api.act("sre1", "POST", "/chaos", {"scenario": BAD}, status=429, code="CHAOS_COOLDOWN")
    # đang có chaos Chaos Mesh → deploy lỗi cũng bị khoá
    await api.act("sre2", "POST", "/chaos", {"scenario": "cart-pod-kill"}, status=202)
    await api.act("lead1", "POST", "/chaos", {"scenario": BAD}, status=409, code="CHAOS_ALREADY_RUNNING")


@needs_chaos
async def test_s108_auto_revert_after_10_minutes_marked_not_a_cause(env, api):
    await api.act("sre1", "POST", "/chaos", {"scenario": BAD}, status=202)
    env.clock.advance(minutes=10, seconds=1)
    assert env.chaos.status(env_user("sre2")).active is None
    assert _env(env) == {"PORT": "3550"}
    [revert] = [b for _, b in _apps(env).patches if "$patch" in json.dumps(b)]
    assert revert["metadata"]["annotations"][ANN_CHANGE_ACTOR] == "system"
    assert "không phải nguyên nhân" in revert["metadata"]["annotations"][ANN_CHANGE_NOTE]
    assert [r for r in env.audit.records() if r.action == "chaos.expire"][-1].actor == "system"


def test_s108_rbac_allows_only_get_patch_on_listed_deployments():
    from pathlib import Path

    docs = yaml.safe_load_all((Path(__file__).parents[2] / "infra/manifests/rbac/rbac.yaml").read_text(encoding="utf-8"))
    role = next(d for d in docs if d and d["kind"] == "Role" and d["metadata"]["name"] == "aiops-chaos-injector")
    [apps_rule] = [r for r in role["rules"] if r["apiGroups"] == ["apps"]]
    assert apps_rule["verbs"] == ["get", "patch"] and apps_rule["resources"] == ["deployments"]
    assert apps_rule["resourceNames"] == sorted({f.deployment for f in DEPLOY_FAULTS.values()})
    assert "redis-cart" not in apps_rule["resourceNames"]


@needs_chaos
async def test_s108_undo_via_hitl_ends_run_without_extra_revision(env, api):
    """G5-27: env lỗi đã bị gỡ ngoài dashboard (rollout undo qua HITL): sự cố kết thúc, chỉ gỡ label (metadata, không
    tạo revision), không patch template thêm lần nào; tiêm lại được sau cooldown như thường."""
    await api.act("sre1", "POST", "/chaos", {"scenario": BAD}, status=202)
    [c] = _apps(env).objects[FAULT.deployment]["spec"]["template"]["spec"]["containers"]
    c["env"] = [e for e in c["env"] if e["name"] not in FAULT.env]  # như template sau rollout undo
    before = len(_apps(env).patches)
    assert env.chaos.status(env_user("sre2")).active is None
    new = [b for _, b in _apps(env).patches[before:]]
    assert new and all("spec" not in b for b in new)  # chỉ metadata
    assert not set(FAULT_LABELS) & set(_apps(env).objects[FAULT.deployment]["metadata"]["labels"])
    assert [r for r in env.audit.records() if r.action == "chaos.clear_external"][-1].actor == "system"
