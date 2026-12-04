"""G4-19: infra/scripts/render.py — mặc định không đổi gì; target khách không chạm namespace app / không NodePort.

Bất biến quan trọng nhất: KHÔNG đặt tham số → mọi object giống hệt nguồn (3 server đang chạy không lệch khi
`make up` chuyển sang apply từ out/render). Trên cluster thật thì `make drift-check` kiểm thêm bằng kubectl diff.
"""

import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra"
_spec = importlib.util.spec_from_file_location("infra_render", INFRA / "scripts/render.py")
render = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(render)

CUSTOMER = {"APP_NAMESPACE": "shop", "WITH_BOUTIQUE": "0", "WITH_CHAOS": "0", "EXPOSE": "clusterip",
            "AIOPS_IMAGE_TAG": "v1.0.0", "AIOPS_APP_ENV": "testing"}


def _load(path: Path) -> list[dict]:
    return [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]


def _rendered(tmp_path: Path, env: dict[str, str]) -> dict[str, list[dict]]:
    out = tmp_path / "render"
    render.render(out, env)
    return {p.relative_to(out).as_posix(): _load(p) for p in sorted(out.rglob("*.yaml"))}  # "/" cả trên Windows


def _all(docs: dict[str, list[dict]]) -> list[dict]:
    return [d for ds in docs.values() for d in ds]


def test_default_target_renders_exactly_the_source(tmp_path):
    got = _rendered(tmp_path, {})
    src = {f"{rel}/{p.name}": _load(p) for rel in render.DIRS for p in sorted((INFRA / rel).glob("*.yaml"))}
    assert got.keys() == src.keys()
    for name in src:
        assert got[name] == src[name], f"render mặc định làm đổi {name}"


def test_default_render_is_idempotent(tmp_path):
    assert _rendered(tmp_path, {}) == _rendered(tmp_path, {})


def test_customer_never_manages_app_namespace(tmp_path):
    docs = _all(_rendered(tmp_path, CUSTOMER))
    ns_names = {d["metadata"]["name"] for d in docs if d["kind"] == "Namespace"}
    # namespace app không nằm trong manifest -> `make down` (delete -f) không thể xoá app của khách
    assert "shop" not in ns_names and "boutique" not in ns_names
    assert "chaos-mesh" not in ns_names
    assert ns_names == {"monitoring", "aiops"}


def test_customer_rbac_moves_to_app_namespace_without_chaos(tmp_path):
    docs = _all(_rendered(tmp_path, CUSTOMER))
    roles = {(d["kind"], d["metadata"]["name"]): d for d in docs if d["kind"] in ("Role", "RoleBinding")}
    assert ("Role", "aiops-chaos-injector") not in roles and ("RoleBinding", "aiops-chaos-injector") not in roles
    assert roles[("Role", "aiops-remediation")]["metadata"]["namespace"] == "shop"
    assert roles[("RoleBinding", "aiops-remediation")]["metadata"]["namespace"] == "shop"
    assert not any(d.get("metadata", {}).get("namespace") == "boutique" for d in docs)


def test_customer_has_no_nodeport_and_no_boutique_left(tmp_path):
    docs = _all(_rendered(tmp_path, CUSTOMER))
    assert not [d["metadata"]["name"] for d in docs if d["kind"] == "Service" and d["spec"].get("type") == "NodePort"]
    assert "jaeger-ui" not in {d["metadata"]["name"] for d in docs if d["kind"] == "Service"}
    assert "boutique" not in yaml.safe_dump_all(docs)


def test_customer_rules_and_backend_env_follow_app_namespace(tmp_path):
    docs = _rendered(tmp_path, CUSTOMER)
    exprs = [r["expr"] for d in docs["manifests/monitoring/rules-saturation.yaml"]
             for g in d["spec"]["groups"] for r in g["rules"]]
    assert exprs and all('namespace="boutique"' not in e for e in exprs)
    assert sum('namespace="shop"' in e for e in exprs) >= 4
    backend = next(d for d in docs["manifests/aiops/backend.yaml"] if d["kind"] == "Deployment")
    for c in backend["spec"]["template"]["spec"]["initContainers"] + backend["spec"]["template"]["spec"]["containers"]:
        assert c["image"].endswith("/aiops-backend:v1.0.0")
    env = {e["name"]: e.get("value") for e in backend["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["BOUTIQUE_NAMESPACE"] == "shop"
    assert env["CHAOS_MODE"] == "fake"
    assert env["APP_VERSION"] == "v1.0.0" and env["APP_ENV"] == "testing"
    assert env["APP_PROFILE"] == "generic"  # G4-20: WITH_BOUTIQUE=0 → profile rỗng nếu không chọn


@pytest.mark.parametrize("extra, profile", [
    ({}, "online-boutique"),
    ({"APP_PROFILE": "generic"}, "generic"),
    ({"APP_PROFILE": "/etc/aiops/profile.yaml"}, "/etc/aiops/profile.yaml"),
])
def test_app_profile_follows_target(tmp_path, extra, profile):
    docs = _rendered(tmp_path, extra)
    backend = next(d for d in docs["manifests/aiops/backend.yaml"] if d["kind"] == "Deployment")
    env = {e["name"]: e.get("value") for e in backend["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["APP_PROFILE"] == profile


@pytest.mark.parametrize("env, msg", [
    ({"APP_NAMESPACE": "monitoring", "WITH_BOUTIQUE": "0"}, "APP_NAMESPACE"),
    ({"APP_NAMESPACE": "Shop", "WITH_BOUTIQUE": "0"}, "APP_NAMESPACE"),
    ({"APP_NAMESPACE": "shop"}, "WITH_BOUTIQUE=1"),
    ({"EXPOSE": "loadbalancer"}, "EXPOSE"),
    ({"WITH_CHAOS": "yes"}, "WITH_CHAOS"),
    ({"APP_PROFILE": "Online Boutique"}, "APP_PROFILE"),
    ({"APP_PROFILE": "/etc/../root/x.yaml"}, "APP_PROFILE"),
    ({"AIOPS_IMAGE_TAG": "v1; rm"}, "AIOPS_IMAGE_TAG"),
])
def test_invalid_params_are_rejected(tmp_path, env, msg):
    with pytest.raises(SystemExit, match=msg):
        render.render(tmp_path / "render", env)


def test_render_only_removes_its_own_files(tmp_path):
    out = tmp_path / "render"
    keep = out / "manifests/aiops/mine.yaml"
    keep.parent.mkdir(parents=True)
    keep.write_text("kind: ConfigMap\n")
    render.render(out, {})
    assert keep.exists()
