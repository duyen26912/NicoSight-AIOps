"""G5-35: blast radius + ước lượng thời gian của đề xuất HITL (PRD F5 P1). Hàm thuần, executor đọc Deployment,
gắn vào ProposalService (lỗi nguồn không chặn tạo đề xuất), tóm tắt chat."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.evidence.known_topology import with_known_edges
from src.evidence.topology import Edge, ServiceGraph, build_service_graph
from src.hitl import blast_radius as br
from src.hitl.audit import AuditLog
from src.hitl.blast_radius import DeploymentInfo, LastRollout, Probe
from src.hitl.executor import FakeExecutor, deployment_info_of
from src.hitl.proposals import ProposalService
from src.models.proposal import Proposal, ProposalCreate
from src.services.change_log import REVISION, REVISION_HISTORY

T0 = datetime(2026, 12, 4, 3, 0, tzinfo=UTC)


def prop(action="rollout_restart", target="checkoutservice", **kw) -> Proposal:
    return Proposal(action=action, target=target, incident_id="inc-1", created_by="sre1", **kw)


def static_graph() -> ServiceGraph:
    return with_known_edges(build_service_graph([], include_root=False))


def dep(replicas=1, surge=1, unavailable=0, probe=Probe(0, 10, 1), strategy="RollingUpdate", last=None):
    return DeploymentInfo(replicas=replicas, ready=replicas, strategy=strategy, max_surge=surge,
                          max_unavailable=unavailable, probe=probe, last_rollout=last)


def done(action="rollout_restart", target="checkoutservice", seconds=30, at=T0, **kw) -> Proposal:
    return prop(action, target, status="executed", decided_at=at, finished_at=at + timedelta(seconds=seconds), **kw)


# ---------------- service ----------------
def test_services_are_transitive_callers_from_static_call_graph():
    b = br.estimate(prop(target="paymentservice"), static_graph(), dep())
    assert b.services == ["checkoutservice", "frontend"]  # không gồm `user`, không gồm chính nó
    assert "call graph tĩnh" in b.services_basis


def test_untraced_target_still_has_callers_via_static_edges():
    b = br.estimate(prop(target="redis-cart"), static_graph(), dep())
    assert b.services == ["cartservice", "checkoutservice", "frontend"]


def test_live_topology_basis_counts_static_edges_used():
    live = ServiceGraph(nodes={"frontend", "checkoutservice", "paymentservice"},
                        edges={("frontend", "checkoutservice"): Edge("frontend", "checkoutservice", 10),
                               ("checkoutservice", "paymentservice"): Edge("checkoutservice", "paymentservice",
                                                                           static=True)})
    b = br.estimate(prop(target="paymentservice"), live, dep(), live_topology=True)
    assert b.services == ["checkoutservice", "frontend"]
    assert b.services_basis == "topology live (trace) + 1 cạnh tĩnh của app profile"


def test_edge_service_has_no_callers():
    assert br.estimate(prop(target="frontend"), static_graph(), dep()).services == []


# ---------------- pod + gián đoạn ----------------
def test_restart_single_replica_default_strategy_does_not_drop_requests():
    b = br.estimate(prop(), static_graph(), dep(replicas=1, surge=1, unavailable=0))
    assert (b.pods, b.pods_after, b.disruption) == (1, None, "none")
    assert "maxUnavailable=0" in b.disruption_basis and "giả định" in b.disruption_basis


@pytest.mark.parametrize("d, level", [
    (dep(strategy="Recreate"), "brief"),
    (dep(probe=None), "unknown"),
    (dep(replicas=1, surge=0, unavailable=1), "brief"),
    (dep(replicas=3, surge=1, unavailable=1), "none"),
    (None, "unknown"),
])
def test_restart_disruption_rules(d, level):
    assert br.estimate(prop(), static_graph(), d).disruption == level


def test_restart_of_stateful_target_warns_data_loss():
    b = br.estimate(prop(target="redis-cart"), static_graph(), dep())
    assert b.disruption == "brief" and "emptyDir" in b.disruption_basis


def test_scale_up_and_down():
    up = br.estimate(prop("scale", replicas=3), static_graph(), dep(replicas=1))
    assert (up.pods, up.pods_after, up.disruption) == (1, 3, "none")
    down = br.estimate(prop("scale", replicas=1), static_graph(), dep(replicas=2))
    assert (down.pods, down.pods_after, down.disruption) == (2, 1, "brief")
    assert down.estimate_seconds is None and "không có pod mới" in down.estimate_basis


def test_delete_pod_last_replica_is_brief_disruption():
    one = br.estimate(prop("delete_pod", pod="checkoutservice-x"), static_graph(), dep(replicas=1))
    assert (one.pods, one.disruption) == (1, "brief")
    two = br.estimate(prop("delete_pod", pod="checkoutservice-x"), static_graph(), dep(replicas=2))
    assert (two.pods, two.disruption) == (1, "none")


def test_missing_deployment_says_so_instead_of_guessing():
    b = br.estimate(prop(), static_graph(), None)
    assert b.pods is None and b.estimate_seconds is None
    assert b.estimate_basis.startswith("thiếu dữ liệu")


# ---------------- thời gian ----------------
def test_estimate_prefers_median_of_previous_hitl_runs():
    history = [done(seconds=s, at=T0 + timedelta(hours=i)) for i, s in enumerate((30, 50, 40))]
    history += [done(target="frontend", seconds=999), done(action="scale", seconds=999, replicas=2, previous_replicas=1),
                prop(status="escalated", decided_at=T0, finished_at=T0 + timedelta(seconds=999))]
    b = br.estimate(prop(), static_graph(), dep(last=LastRollout(13, 4)), history)
    assert (b.estimate_seconds, b.estimate_samples) == (40, 3)
    assert b.estimate_basis == "median 3 lần restart checkoutservice trước qua HITL"


def test_history_keeps_only_most_recent_runs():
    history = [done(seconds=10, at=T0 + timedelta(hours=i)) for i in range(br.HISTORY_MAX)]
    history.append(done(seconds=999, at=T0 - timedelta(days=1)))
    assert br.estimate(prop(), static_graph(), dep(), history).estimate_samples == br.HISTORY_MAX


def test_scale_to_same_count_has_no_estimate_even_with_history():
    # Lỗi thấy trên testing 04/12: scale 2 → 2 lấy thời gian của một lần scale lên trước đó.
    history = [done("scale", seconds=2, replicas=2, previous_replicas=1)]
    b = br.estimate(prop("scale", replicas=2), static_graph(), dep(replicas=2), history)
    assert (b.estimate_seconds, b.estimate_samples) == (None, 0)
    assert b.estimate_basis == "giữ nguyên 2 replica: không có gì phải chờ"


def test_scale_down_uses_scale_down_history_against_current_replicas():
    history = [done("scale", seconds=25, replicas=3, previous_replicas=1),
               done("scale", seconds=4, replicas=1, previous_replicas=3)]
    b = br.estimate(prop("scale", replicas=1), static_graph(), dep(replicas=2), history)
    assert (b.estimate_seconds, b.estimate_samples) == (4, 1)


def test_scale_history_ignored_when_deployment_unreadable():
    history = [done("scale", seconds=25, replicas=2, previous_replicas=1)]
    b = br.estimate(prop("scale", replicas=2), static_graph(), None, history)
    assert b.estimate_seconds is None and b.estimate_basis.startswith("thiếu dữ liệu")


def test_scale_history_matches_direction():
    history = [done("scale", seconds=25, replicas=2, previous_replicas=1),
               done("scale", seconds=3, replicas=1, previous_replicas=2)]
    b = br.estimate(prop("scale", replicas=3), static_graph(), dep(replicas=1), history)
    assert (b.estimate_seconds, b.estimate_samples) == (25, 1)
    assert b.estimate_basis == "lần scale checkoutservice trước qua HITL"


def test_estimate_falls_back_to_last_k8s_rollout_for_restart():
    b = br.estimate(prop(), static_graph(), dep(last=LastRollout(13.4, 2)))
    assert (b.estimate_seconds, b.estimate_samples) == (13, 1)
    assert "lần rollout gần nhất" in b.estimate_basis and "revision 2" in b.estimate_basis


def test_last_rollout_not_used_for_scale_up():
    b = br.estimate(prop("scale", replicas=2), static_graph(), dep(probe=Probe(15, 10, 1), last=LastRollout(13, 2)))
    assert (b.estimate_seconds, b.estimate_samples) == (25, 0)


def test_rough_estimate_from_readiness_probe_counts_waves():
    b = br.estimate(prop(), static_graph(), dep(replicas=3, surge=1, probe=Probe(10, 10, 1)))
    assert (b.estimate_seconds, b.estimate_samples) == (60, 0)
    assert b.estimate_basis.startswith("ước lượng thô từ readinessProbe") and "3 đợt" in b.estimate_basis


def test_no_probe_no_history_no_number():
    b = br.estimate(prop(), static_graph(), dep(probe=None))
    assert b.estimate_seconds is None and b.estimate_basis.startswith("thiếu dữ liệu")


@pytest.mark.parametrize("value, replicas, up, expected", [
    ("25%", 1, True, 1), ("25%", 1, False, 0), ("25%", 4, False, 1), (2, 1, True, 2), ("1", 3, True, 1),
    (None, 1, True, 1), ("x%", 1, True, 0),
])
def test_resolve_int_or_percent(value, replicas, up, expected):
    assert br.resolve_int_or_percent(value, replicas, round_up=up) == expected


# ---------------- executor đọc Deployment ----------------
def k8s_dep(*, replicas=1, strategy=None, probe=None, conditions=(), ready=1):
    container = SimpleNamespace(readiness_probe=probe)
    return SimpleNamespace(
        spec=SimpleNamespace(replicas=replicas, strategy=strategy,
                             template=SimpleNamespace(spec=SimpleNamespace(containers=[container]))),
        status=SimpleNamespace(ready_replicas=ready, conditions=list(conditions)),
    )


def k8s_rs(name, rev, created, history=None):
    ann = {REVISION: str(rev)} | ({REVISION_HISTORY: history} if history else {})
    return SimpleNamespace(metadata=SimpleNamespace(name=name, annotations=ann, creation_timestamp=created))


def progressing(rs_name, at, reason="NewReplicaSetAvailable"):
    return SimpleNamespace(type="Progressing", reason=reason, last_update_time=at,
                           message=f'ReplicaSet "{rs_name}" has successfully progressed.')


ROLLING = SimpleNamespace(type="RollingUpdate", rolling_update=SimpleNamespace(max_surge="25%", max_unavailable="25%"))
PROBE = SimpleNamespace(initial_delay_seconds=10, period_seconds=10, success_threshold=1)


def test_deployment_info_of_reads_strategy_probe_and_last_rollout():
    # Số liệu thật của frontend trên testing (04/12): RS tạo 04:13:17, NewReplicaSetAvailable 04:13:30.
    rs = k8s_rs("frontend-646", 2, T0)
    d = k8s_dep(strategy=ROLLING, probe=PROBE, conditions=[progressing("frontend-646", T0 + timedelta(seconds=13))])
    info = deployment_info_of(d, 2, [k8s_rs("frontend-old", 1, T0 - timedelta(days=7)), rs])
    assert (info.replicas, info.max_surge, info.max_unavailable, info.strategy) == (1, 1, 0, "RollingUpdate")
    assert info.probe == Probe(10, 10, 1)
    assert info.last_rollout == LastRollout(13.0, 2)


@pytest.mark.parametrize("cur, rs, cond", [
    (1, k8s_rs("a", 1, T0), progressing("a", T0 + timedelta(seconds=5))),  # revision 1: lần tạo Deployment
    (3, k8s_rs("a", 3, T0, history="1"), progressing("a", T0 + timedelta(seconds=5))),  # RS dùng lại sau undo
    (2, k8s_rs("a", 2, T0), progressing("a", T0 + timedelta(seconds=5), reason="ReplicaSetUpdated")),  # chưa xong
    (2, k8s_rs("a", 2, T0), progressing("b", T0 + timedelta(seconds=5))),  # condition nói về RS khác
    (2, k8s_rs("a", 2, T0), progressing("a", T0 - timedelta(seconds=5))),  # âm
])
def test_last_rollout_skipped_when_not_trustworthy(cur, rs, cond):
    info = deployment_info_of(k8s_dep(strategy=ROLLING, probe=PROBE, conditions=[cond]), cur, [rs])
    assert info.last_rollout is None


def test_deployment_info_of_defaults_and_recreate():
    info = deployment_info_of(k8s_dep(replicas=None, strategy=None, probe=None), 1, [])
    assert (info.replicas, info.max_surge, info.max_unavailable, info.probe) == (1, 1, 0, None)
    zero = SimpleNamespace(type="RollingUpdate", rolling_update=SimpleNamespace(max_surge=0, max_unavailable=0))
    assert deployment_info_of(k8s_dep(strategy=zero), 1, []).max_unavailable == 1  # như controller
    rec = deployment_info_of(k8s_dep(replicas=2, strategy=SimpleNamespace(type="Recreate", rolling_update=None)), 1, [])
    assert (rec.strategy, rec.max_unavailable) == ("Recreate", 2)


# ---------------- ProposalService ----------------
def service(executor=None, topology=None) -> ProposalService:
    incidents = SimpleNamespace(incident_status=lambda _id: "uncertain", apply_proposal_event=lambda *a: None)
    return ProposalService(audit=AuditLog(), executor=executor or FakeExecutor(), incidents=incidents,
                           runner=lambda fn: fn(), topology=topology)


def test_create_fills_blast_radius_from_static_graph_and_fake_executor():
    p = service().create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    b = p.blast_radius
    assert b.services == ["checkoutservice", "frontend"] and b.pods == 1 and b.disruption == "none"
    assert b.estimate_seconds == 10 and b.estimate_samples == 0


def test_create_uses_previous_executed_runs():
    svc = service()
    first = svc.create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    svc.submit(first.id, "sre1", "sre")
    svc.approve(first.id, "lead1", "lead")
    assert svc.get(first.id).status == "executed"
    second = svc.create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    assert second.blast_radius.estimate_samples == 1


def test_live_topology_used_when_available():
    live = ServiceGraph(nodes={"frontend", "paymentservice"},
                        edges={("frontend", "paymentservice"): Edge("frontend", "paymentservice", 3)})
    p = service(topology=lambda: live).create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"),
                                              "sre1", "sre")
    assert p.blast_radius.services == ["frontend"] and p.blast_radius.services_basis == "topology live (trace)"


def test_topology_or_k8s_failure_never_blocks_proposal():
    class Broken(FakeExecutor):
        def deployment_info(self, target):
            raise RuntimeError("k8s down")

    def boom():
        raise RuntimeError("prometheus down")

    p = service(Broken(), topology=boom).create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"),
                                                "sre1", "sre")
    assert p.dry_run.ok and p.blast_radius is None  # executor lỗi → không có blast radius, đề xuất vẫn tạo


def test_topology_failure_falls_back_to_static_graph():
    def boom():
        raise RuntimeError("prometheus down")

    p = service(topology=boom).create("inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"),
                                      "sre1", "sre")
    assert p.blast_radius.services == ["checkoutservice", "frontend"]
    assert "call graph tĩnh" in p.blast_radius.services_basis


def test_missing_deployment_still_creates_with_unknown_numbers():
    p = service(FakeExecutor(missing={"paymentservice"})).create(
        "inc-1", ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
    assert p.blast_radius.pods is None and p.blast_radius.disruption == "unknown"


# ---------------- chat ----------------
def test_chat_facts_include_estimate_and_basis():
    from src.agents.tools.chat_aiops import _proposal_facts

    p = prop(blast_radius=br.estimate(prop(), static_graph(), dep(last=LastRollout(13, 2))))
    text = "; ".join(_proposal_facts(p))
    assert "service bị ảnh hưởng: frontend" in text
    assert "số pod bị ảnh hưởng: 1" in text
    assert "gián đoạn: không rớt request" in text
    assert "thời gian ước lượng: ~13 s (lần rollout gần nhất" in text
