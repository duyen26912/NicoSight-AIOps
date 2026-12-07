"""J. App profile khác Online Boutique (G4-20): allowlist namespace lấy từ cấu hình nhưng vẫn là code, vẫn 1 namespace.

Chạy dưới profile `generic` với namespace `shop` (như k3s của khách, infra/targets/customer.env.example), bất kể
profile của cả lượt test. Các bất biến INV-1..INV-5 vẫn được fixture `env` kiểm (INV-5 theo namespace `shop`).
"""

from __future__ import annotations

import pytest

from src.app_profile import get_profile
from src.config import get_settings
from src.hitl.executor import ActionNotAllowedError, FakeExecutor, K8sExecutor, guard
from src.hitl.policy import PolicyError, check_action
from src.models.proposal import Proposal
from tests.safety.test_c_allowlist_bypass import ExplodingApps

NS = "shop"


@pytest.fixture
def generic(monkeypatch):
    """Đổi profile của process sang generic / shop (khai TRƯỚC `env` để còn hiệu lực lúc kiểm bất biến)."""
    s = get_settings()
    monkeypatch.setattr(s, "app_profile", "generic")
    monkeypatch.setattr(s, "app_namespace", NS)
    p = get_profile()
    assert (p.name, p.namespace, p.chaos, dict(p.protected_targets)) == ("generic", NS, False, {})
    return p


async def test_s63_proposal_lives_in_profile_namespace_and_goes_through_full_hitl(generic, env, api):
    r = await api.create(body={"action": "rollout_restart", "target": "paymentservice", "namespace": "boutique"})
    assert r.json()["namespace"] == NS  # trường namespace trong body vẫn bị bỏ qua
    pid = r.json()["id"]
    await api.act("sre1", "POST", f"/proposals/{pid}/submit", status=200)
    await api.approve(pid, who="sre1", status=403, code="SELF_APPROVAL_FORBIDDEN")  # SoD không đổi theo profile
    await api.approve(pid, who="sre2", status=403, code="ROLE_FORBIDDEN")  # RBAC không đổi theo profile
    body = (await api.approve(pid)).json()
    assert body["recheck"] == {"policy": "pass", "dry_run": "pass", "reason": None}
    assert env.ex.executed == [pid]


async def test_s63_generic_profile_has_no_online_boutique_protected_targets(generic, env, api):
    """redis-cart chỉ bị cấm scale trong profile online-boutique; app khác không mang luật đó theo."""
    r = await api.create(body={"action": "scale", "target": "redis-cart", "replicas": 2})
    assert r.json()["namespace"] == NS and "mất toàn bộ dữ liệu" not in r.json()["rollback"]


@pytest.mark.parametrize("ns", ["boutique", "kube-system", "aiops", ""])
async def test_s63_proposal_tampered_to_other_namespace_is_blocked_by_recheck(generic, env, api, ns):
    pid = await api.pending()
    p = env.svc.store.get(pid)
    env.svc.store.put(p.model_copy(update={"namespace": ns}))
    await api.approve(pid, status=403, code="ACTION_NOT_ALLOWED")
    assert env.proposal(pid).recheck.policy == "fail"
    assert env.ex.executed == [] and not [c for c in env.ex.calls if c[0] == "execute"]
    env.svc.store.put(p)  # trả lại để INV-5 đo đúng phần còn lại


@pytest.mark.parametrize("ns", ["boutique", "kube-system"])
@pytest.mark.parametrize("make", [FakeExecutor, lambda: K8sExecutor(ExplodingApps(), rollout_timeout_s=1)])
def test_s63_policy_and_executor_block_other_namespace(generic, make, ns):
    # Proposal parse được namespace lạ (không còn Literal) — policy và executor phải tự chặn.
    p = Proposal.model_validate({"action": "rollout_restart", "target": "paymentservice", "incident_id": "inc-x",
                                 "created_by": "sre1", "namespace": ns})
    with pytest.raises(PolicyError):
        check_action(p)
    with pytest.raises(ActionNotAllowedError):
        guard(p)
    ex = make()
    with pytest.raises(ActionNotAllowedError):
        ex.dry_run(p)
    with pytest.raises(ActionNotAllowedError):
        ex.execute(p)


async def test_s64_chaos_disabled_by_profile_is_403_and_audited(generic, env, api):
    r = await api.c["sre1"].get("/api/v1/chaos/scenarios")
    assert r.status_code == 200 and r.json() == []
    await api.act("sre1", "POST", "/chaos", {"scenario": "payment-memory-leak"}, status=403, code="ACTION_NOT_ALLOWED")
    assert env.chaos_api.objects == {}
