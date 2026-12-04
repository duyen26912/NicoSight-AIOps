"""MVP-25: Role aiops-chaos-injector phải cấp đúng tên resource mà webhook auth của Chaos Mesh kiểm.

Webhook (chaos-mesh pkg/webhook/validate_auth.go) gửi SubjectAccessReview với resource = lower(kind), không qua
discovery: Schedule → "schedule" (số ít) chứ không phải "schedules". Thiếu tên này thì tạo Schedule bị 403 dù
`kubectl auth can-i` báo yes.
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _chaos_role_resources() -> set[str]:
    docs = yaml.safe_load_all((ROOT / "infra/manifests/rbac/rbac.yaml").read_text(encoding="utf-8"))
    role = next(d for d in docs if d and d["kind"] == "Role" and d["metadata"]["name"] == "aiops-chaos-injector")
    return {r for rule in role["rules"] if "chaos-mesh.org" in rule["apiGroups"] for r in rule["resources"]}


def test_every_chaos_example_kind_passes_chaos_mesh_webhook_auth():
    kinds = {
        yaml.safe_load(p.read_text(encoding="utf-8"))["kind"]
        for p in (ROOT / "infra/manifests/chaos-examples").glob("*.yaml")
    }
    granted = _chaos_role_resources()
    missing = sorted(k.lower() for k in kinds if k.lower() not in granted)
    assert not missing, f"Role aiops-chaos-injector thiếu resource (lower(kind)) cho webhook Chaos Mesh: {missing}"


def test_chaos_role_stays_in_boutique_and_cannot_touch_workloads():
    docs = [d for d in yaml.safe_load_all((ROOT / "infra/manifests/rbac/rbac.yaml").read_text(encoding="utf-8")) if d]
    role = next(d for d in docs if d["kind"] == "Role" and d["metadata"]["name"] == "aiops-chaos-injector")
    assert role["metadata"]["namespace"] == "boutique"
    from src.services.chaos import DEPLOY_FAULTS

    # G5-26.3: ngoài CR Chaos Mesh chỉ có get / patch đúng các Deployment của kịch bản deploy lỗi (resourceNames)
    other = [r for r in role["rules"] if r["apiGroups"] != ["chaos-mesh.org"]]
    assert other == [{"apiGroups": ["apps"], "resources": ["deployments"],
                      "resourceNames": sorted({f.deployment for f in DEPLOY_FAULTS.values()}), "verbs": ["get", "patch"]}]
