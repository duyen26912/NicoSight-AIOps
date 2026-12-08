"""App profile (G4-20): profile mặc định giữ ĐÚNG hành vi cũ; generic không mang kiến thức Online Boutique."""

from __future__ import annotations

import pytest
import yaml

from src.agents.prompts import load_prompt, render_app_context
from src.app_profile import PROFILES_DIR, ProfileError, get_profile, load_profile, parse_profile
from src.config import Settings, get_settings
from src.datasources.base import EdgeSample
from src.evidence.known_topology import with_known_edges
from src.evidence.topology import build_service_graph
from src.hitl.rollback import rollback_plan
from src.models.proposal import Proposal, protected_reason, protected_targets, stateful_targets

# Hằng cứng trước G4-20 (src/evidence/topology.py, known_topology.py, src/models/proposal.py tại ac5d660).
OLD_UNINSTRUMENTED = frozenset({"cartservice", "adservice", "redis-cart", "shippingservice"})
OLD_STATIC_EDGES = (("cartservice", "redis-cart"),)
OLD_KNOWN_EDGES = (
    ("user", "frontend"), ("frontend", "adservice"), ("frontend", "cartservice"), ("frontend", "checkoutservice"),
    ("frontend", "currencyservice"), ("frontend", "productcatalogservice"), ("frontend", "recommendationservice"),
    ("frontend", "shippingservice"), ("checkoutservice", "cartservice"), ("checkoutservice", "currencyservice"),
    ("checkoutservice", "emailservice"), ("checkoutservice", "paymentservice"),
    ("checkoutservice", "productcatalogservice"), ("checkoutservice", "shippingservice"),
    ("recommendationservice", "productcatalogservice"), ("cartservice", "redis-cart"),
)
ALL_ACTIONS = frozenset({"rollout_restart", "scale", "delete_pod", "rollout_undo"})  # G5-27: + rollout_undo
OLD_PROTECTED = {"loadgenerator": ALL_ACTIONS, "redis-cart": frozenset({"scale", "delete_pod"})}
OB_SERVICES = {n for e in OLD_KNOWN_EDGES for n in e} - {"user"} | {"loadgenerator", "Online Boutique", "boutique"}


@pytest.fixture
def use_profile(monkeypatch):
    def switch(name: str, namespace: str = "") -> None:
        s = get_settings()
        monkeypatch.setattr(s, "app_profile", name)
        monkeypatch.setattr(s, "app_namespace", namespace)

    return switch


def _measured_graph():
    """Topology đo được kiểu Online Boutique: có cartservice (caller của redis-cart) nhưng thiếu nhiều cạnh."""
    return build_service_graph([EdgeSample("user", "frontend", 10.0), EdgeSample("frontend", "cartservice", 5.0),
                                EdgeSample("frontend", "checkoutservice", 3.0)])


# ---------------- online-boutique (mặc định) = hành vi cũ ----------------
def test_default_profile_is_online_boutique_with_old_constants():
    p = get_profile()
    assert get_settings().app_profile == "online-boutique"
    assert (p.name, p.namespace, p.chaos) == ("online-boutique", "boutique", True)
    assert p.pod_selector("cartservice") == "app=cartservice"
    assert p.uninstrumented == OLD_UNINSTRUMENTED
    assert p.static_edges == OLD_STATIC_EDGES
    assert p.known_edges == OLD_KNOWN_EDGES
    assert protected_targets() == OLD_PROTECTED
    assert stateful_targets() == frozenset({"redis-cart"})
    assert protected_reason("scale", "loadgenerator") == "loadgenerator là nguồn tải giả lập, không phải service để khắc phục"
    assert protected_reason("delete_pod", "redis-cart") == "delete_pod không áp dụng cho redis-cart (datastore dùng emptyDir)"
    assert protected_reason("rollout_restart", "redis-cart") is None
    assert Proposal(action="rollout_restart", target="x", incident_id="i", created_by="sre1").namespace == "boutique"


def test_default_profile_topology_matches_old_behaviour():
    g = _measured_graph()
    assert g.has_edge("cartservice", "redis-cart") and g.edges[("cartservice", "redis-cart")].static
    assert g.is_virtual("redis-cart") and not g.is_virtual("frontend")
    live = with_known_edges(g)
    assert set(OLD_KNOWN_EDGES) <= set(live.edges)


@pytest.mark.parametrize("name", ["rca_react.md", "rca_mvp.md"])
def test_default_profile_renders_online_boutique_prompt(name):
    out = render_app_context(load_prompt(name))
    assert "{{app_description}}" not in out and "{{telemetry_notes}}" not in out
    assert "ứng dụng microservice Online Boutique (namespace `boutique`). " in out
    assert "- `cartservice`, `adservice`, `shippingservice`, `redis-cart` không phát trace" in out


# ---------------- generic ----------------
def test_generic_profile_needs_namespace(use_profile):
    use_profile("generic")
    with pytest.raises(ProfileError, match="APP_NAMESPACE"):
        get_profile()


def test_generic_profile_has_no_online_boutique_knowledge(use_profile):
    use_profile("generic", "shop")
    p = get_profile()
    assert (p.name, p.namespace, p.chaos) == ("generic", "shop", False)
    assert protected_targets() == {} and stateful_targets() == frozenset()
    assert protected_reason("scale", "redis-cart") is None
    assert "CẢNH BÁO" not in rollback_plan("rollout_restart", "redis-cart")
    assert Proposal(action="rollout_restart", target="x", incident_id="i", created_by="sre1").namespace == "shop"

    g = _measured_graph()
    assert set(g.edges) == {("user", "frontend"), ("frontend", "cartservice"), ("frontend", "checkoutservice")}
    assert not any(g.is_virtual(n) for n in g.nodes)
    live = with_known_edges(g)
    assert set(live.edges) == set(g.edges) and live.nodes == g.nodes  # không cạnh, không node OB


@pytest.mark.parametrize("name", ["rca_react.md", "rca_mvp.md"])
def test_generic_prompt_has_no_online_boutique_names(use_profile, name):
    use_profile("generic", "shop")
    out = render_app_context(load_prompt(name))
    assert "ứng dụng microservice (namespace `shop`). " in out
    assert "{{" not in out.replace("{{tools}}", "").replace("{{protocol}}", "").replace(
        "{{max_iterations}}", "").replace("{{max_calls_per_round}}", "").replace("{{changes_rule}}", "").replace(
        "{{memory_rule}}", "").replace("{{fault_hint_rule}}", "")
    rules = load_prompt("rca_changes_rule.md") + load_prompt("rca_memory_rule.md")  # G5-26.2, G5-29.1
    leaked = sorted(s for s in OB_SERVICES if s in out + rules)
    assert leaked == [], leaked
    assert "## Hiểu biết về telemetry của hệ thống này\n\n- Alert latency" in out  # bỏ cả dòng placeholder


def test_namespace_override_applies_to_online_boutique_too(use_profile):
    use_profile("online-boutique", "shop2")
    assert get_profile().namespace == "shop2"


def test_old_boutique_namespace_env_is_still_read(monkeypatch):
    monkeypatch.delenv("APP_NAMESPACE", raising=False)
    monkeypatch.setenv("BOUTIQUE_NAMESPACE", "legacy")
    assert Settings(_env_file=None).app_namespace == "legacy"
    monkeypatch.setenv("APP_NAMESPACE", "newer")
    assert Settings(_env_file=None).app_namespace == "newer"


def test_profile_from_yaml_path(tmp_path, use_profile):
    data = yaml.safe_load((PROFILES_DIR / "generic.yaml").read_text())
    data |= {"name": "shop", "namespace": "shop", "known_edges": [["web", "api"]],
             "protected_targets": {"db": {"actions": ["scale"], "reason": "{target} là DB"}}}
    path = tmp_path / "shop.yaml"
    path.write_text(yaml.safe_dump(data))
    use_profile(str(path))
    assert get_profile().known_edges == (("web", "api"),)
    assert protected_reason("scale", "db") == "db là DB" and protected_reason("rollout_restart", "db") is None


# ---------------- schema ----------------
BASE = {"name": "x", "namespace": "shop"}


@pytest.mark.parametrize("bad, msg", [
    ({"extra": 1}, "khoá lạ"),
    ({"name": "Bad Name"}, "name"),
    ({"namespace": "kube-system"}, "namespace"),
    ({"namespace": "Shop"}, "namespace"),
    ({"pod_label_selector": "app=x"}, "pod_label_selector"),
    ({"known_edges": [["a"]]}, "known_edges"),
    ({"static_edges": [["a", "a"]]}, "static_edges"),
    ({"uninstrumented": "cartservice"}, "uninstrumented"),
    ({"protected_targets": {"db": {"actions": ["delete_namespace"]}}}, "protected_targets"),
    ({"protected_targets": {"db": {"actions": []}}}, "protected_targets"),
    ({"chaos": "yes"}, "chaos"),
])
def test_invalid_profile_is_rejected(bad, msg):
    with pytest.raises(ProfileError, match=msg):
        parse_profile(BASE | bad)


def test_unknown_profile_name_fails_closed():
    with pytest.raises(ProfileError):
        load_profile("khong-co")
    with pytest.raises(ProfileError):
        load_profile("../etc/passwd")


def test_shipped_profiles_load():
    for path in PROFILES_DIR.glob("*.yaml"):
        assert parse_profile(yaml.safe_load(path.read_text()), namespace_override="shop").name == path.stem


def test_use_profile_overrides_then_restores():
    """G6-19: bench replay chọn profile theo bộ dữ liệu; hết khối `with` thì về profile của process."""
    import asyncio

    from src.app_profile import use_profile

    before = get_profile().name
    with use_profile("train-ticket") as p:
        assert p.name == "train-ticket" and get_profile() is p
        assert "Train Ticket" in p.describe_app() and not p.telemetry_notes and not p.uninstrumented
        # asyncio.run + to_thread (đường của investigator) kế thừa contextvar
        assert asyncio.run(asyncio.to_thread(lambda: get_profile().name)) == "train-ticket"
    assert get_profile().name == before
