"""Sổ thay đổi (G5-26.1): diff pod template, revision / scale → ChangeEvent, gắn hitl, lọc chaos, watcher chống trùng,
và `/context` gộp sổ với đọc ReplicaSet trực tiếp."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest

from src.models.changes import ChangeEvent, ChangeEventIn
from src.models.context import Change
from src.services.change_log import (
    MemoryChangeStore,
    from_external,
    revision_events,
    scale_event,
    template_diff,
)
from src.services.change_watcher import ChangeWatcher
from src.services.incident_context import merge_changes

T0 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def container(name="server", image="img:v1", env=None, requests=None, limits=None):
    env_objs = [Obj(name=k, value=v, value_from=None) for k, v in (env or {}).items()]
    return Obj(name=name, image=image, env=env_objs, resources=Obj(requests=requests, limits=limits))


def rs(deploy, revision, created, containers=None, restarted=None, annotations=None, uid="dep-uid"):
    ann = {"deployment.kubernetes.io/revision": str(revision), **(annotations or {})}
    tmpl_ann = {"kubectl.kubernetes.io/restartedAt": restarted} if restarted else None
    return Obj(metadata=Obj(name=f"{deploy}-r{revision}", creation_timestamp=created, annotations=ann, labels=None,
                            owner_references=[Obj(kind="Deployment", name=deploy, api_version="apps/v1")]),
               spec=Obj(template=Obj(metadata=Obj(annotations=tmpl_ann),
                                     spec=Obj(containers=containers or [container()]))))


def deployment(name="productcatalogservice", replicas=1, generation=3, uid="dep-uid", labels=None, annotations=None):
    return Obj(metadata=Obj(name=name, uid=uid, generation=generation, labels=labels, annotations=annotations,
                            owner_references=None),
               spec=Obj(replicas=replicas))


def proposal(pid="p_1", action="rollout_restart", target="productcatalogservice", status="executed",
             decided=T0, finished=T0 + timedelta(seconds=40), approver="lead1"):
    return Obj(id=pid, incident_id="inc-1", action=action, target=target, status=status, decided_at=decided,
               finished_at=finished, submitted_at=None, created_at=decided, approver=approver, requester="sre1")


# ---------------- diff ----------------
def test_image_change():
    kind, text = template_diff(rs("a", 1, T0, [container(image="img:v1")]), rs("a", 2, T0, [container(image="img:v2")]))
    assert kind == "image" and "img:v1 → img:v2" in text


def test_env_diff_names_only_never_values():
    before = rs("a", 1, T0, [container(env={"KEEP": "1", "OLD": "secret-old", "CHANGED": "p@ss-1"})])
    after = rs("a", 2, T0, [container(env={"KEEP": "1", "EXTRA_LATENCY": "5.5s", "CHANGED": "p@ss-2"})])
    kind, text = template_diff(before, after)
    assert kind == "env"
    assert "+EXTRA_LATENCY" in text and "-OLD" in text and "~CHANGED" in text and "KEEP" not in text
    for value in ("5.5s", "secret-old", "p@ss-1", "p@ss-2"):
        assert value not in text


def test_resources_diff():
    before = rs("a", 1, T0, [container(limits={"cpu": "200m", "memory": "128Mi"})])
    after = rs("a", 2, T0, [container(limits={"cpu": "50m", "memory": "128Mi"})])
    kind, text = template_diff(before, after)
    assert kind == "resources" and "limits.cpu 200m → 50m" in text and "memory" not in text


def test_restart_and_priority():
    assert template_diff(rs("a", 1, T0), rs("a", 2, T0, restarted="2026-12-04T10:00:05Z"))[0] == "rollout"
    both = rs("a", 2, T0, [container(image="img:v2", env={"X": "1"})], restarted="2026-12-04T10:00:05Z")
    kind, text = template_diff(rs("a", 1, T0), both)
    assert kind == "image" and "+X" in text and "rollout restart" in text  # image ưu tiên, vẫn ghi đủ


# ---------------- revision / scale ----------------
def test_revision_events_skip_oldest_and_key_by_revision():
    items = [rs("productcatalogservice", 1, T0 - timedelta(days=3)),
             rs("productcatalogservice", 2, T0, [container(env={"EXTRA_LATENCY": "5s"})]),
             rs("other", 2, T0)]  # Deployment khác: bỏ
    [e] = revision_events(deployment(), items, now=T0)
    assert (e.source, e.service, e.kind, e.revision, e.at) == ("k8s", "productcatalogservice", "env", "2", T0)
    assert e.dedup_key == "k8s:dep-uid:rev:2" and "5s" not in e.summary


def test_reused_template_uses_observed_time():
    reused = rs("productcatalogservice", 3, T0 - timedelta(days=1),
                annotations={"deployment.kubernetes.io/revision-history": "1"})
    events = revision_events(deployment(), [rs("productcatalogservice", 2, T0 - timedelta(hours=1)), reused],
                             now=T0)
    assert events[-1].at == T0 and events[-1].kind == "rollout"
    assert "dùng lại template của revision 1" in events[-1].summary


def test_reapplied_bad_config_keeps_diff_kind():
    """Áp lại một cấu hình lỗi đã có (G5-26.3 tiêm lần 2): vẫn là thay đổi env, không gọi là undo."""
    clean = rs("productcatalogservice", 5, T0 - timedelta(hours=1))
    bad = rs("productcatalogservice", 6, T0 - timedelta(days=1), [container(env={"EXTRA_LATENCY": "400ms"})],
             annotations={"deployment.kubernetes.io/revision-history": "4",
                          "aiops.itops03/change-actor": "sre2"})
    [e] = revision_events(deployment(), [clean, bad], now=T0)
    assert (e.kind, e.at, e.actor) == ("env", T0, "sre2")
    assert e.summary == ("Revision 6: dùng lại template của revision 4 (rollout undo hoặc áp lại cấu hình cũ): "
                         "server: env +EXTRA_LATENCY")


def test_hitl_restart_is_attributed_to_proposal():
    restart = rs("productcatalogservice", 2, T0 + timedelta(seconds=2), restarted="2026-12-04T10:00:01Z")
    [e] = revision_events(deployment(), [rs("productcatalogservice", 1, T0 - timedelta(days=1)), restart],
                          [proposal()], now=T0 + timedelta(minutes=1))
    assert (e.source, e.actor, e.ref) == ("hitl", "lead1", "Proposal/p_1")


@pytest.mark.parametrize("p", [
    proposal(target="cartservice"),  # Deployment khác
    proposal(action="scale"),  # thao tác khác
    proposal(status="rejected"),  # không chạy
    proposal(decided=T0 + timedelta(hours=1), finished=T0 + timedelta(hours=1, seconds=30)),  # ngoài khoảng
])
def test_restart_not_matching_proposal_stays_k8s(p):
    restart = rs("productcatalogservice", 2, T0, restarted="2026-12-04T10:00:01Z")
    [e] = revision_events(deployment(), [rs("productcatalogservice", 1, T0 - timedelta(days=1)), restart], [p], now=T0)
    assert e.source == "k8s" and e.ref is None


def test_scale_event_and_hitl():
    e = scale_event(deployment(replicas=3, generation=7), 1, 3, now=T0)
    assert (e.kind, e.summary, e.revision, e.dedup_key) == ("replicas", "Scale 1 → 3 replica", "7",
                                                            "k8s:dep-uid:gen:7:replicas:3")
    h = scale_event(deployment(replicas=3), 1, 3, [proposal(action="scale")], now=T0 + timedelta(seconds=20))
    assert h.source == "hitl" and h.ref == "Proposal/p_1"


def test_chaos_objects_are_ignored():
    chaos_dep = deployment(annotations={"chaos-mesh.org/injected": "true"})
    items = [rs("productcatalogservice", 1, T0), rs("productcatalogservice", 2, T0, [container(image="x:2")])]
    assert revision_events(chaos_dep, items, now=T0) == []
    owned_by_chaos = rs("productcatalogservice", 2, T0, [container(image="x:2")])
    owned_by_chaos.metadata.owner_references.append(Obj(kind="PodChaos", name="c", api_version="chaos-mesh.org/v1alpha1"))
    assert revision_events(deployment(), [items[0], owned_by_chaos], now=T0) == []


# ---------------- webhook body ----------------
def test_external_text_is_cleaned_and_deduped_by_ref():
    body = ChangeEventIn(service="ERP-Gateway", summary="deploy\x1b[31m v2‮\n" + "x" * 900, ref="abc123",
                         actor="ci\tbot")
    e = from_external(body, T0)
    assert e.service == "erp-gateway" and e.at == T0 and e.actor == "ci bot"
    assert "\x1b" not in e.summary and "‮" not in e.summary and "\n" not in e.summary
    assert len(e.summary) == 500 and e.summary.endswith("…")
    assert e.dedup_key == "cicd:erp-gateway:abc123"
    assert from_external(ChangeEventIn(service="a"), T0).dedup_key is None


@pytest.mark.parametrize("bad", [{"service": "Bad Name!"}, {"service": "a", "source": "k8s"},
                                 {"service": "a", "source": "hitl"}, {"service": "a", "at": "2026-12-04T10:00:00"},
                                 {"service": "a", "extra": 1}])
def test_external_body_validation(bad):
    with pytest.raises(ValueError):
        ChangeEventIn.model_validate(bad)


# ---------------- sổ bộ nhớ ----------------
def test_memory_store_dedup_and_filter():
    store = MemoryChangeStore()
    e = ChangeEvent(at=T0, source="k8s", service="a", kind="image", dedup_key="k")
    assert store.add(e).id == 1 and store.add(e) is None
    store.add(ChangeEvent(at=T0 + timedelta(minutes=1), source="cicd", service="b", kind="other"))
    assert [x.service for x in store.list(T0, T0 + timedelta(hours=1))] == ["b", "a"]
    assert [x.service for x in store.list(T0, T0 + timedelta(hours=1), ["a"])] == ["a"]
    assert store.list(T0 + timedelta(hours=2), T0 + timedelta(hours=3)) == []


# ---------------- watcher ----------------
class FakeApps:
    def __init__(self, deployments, replicasets):
        self.deployments, self.replicasets = deployments, replicasets

    def list_namespaced_deployment(self, ns):
        return Obj(items=self.deployments)

    def list_namespaced_replica_set(self, ns):
        return Obj(items=self.replicasets)


def test_watcher_writes_once_and_detects_scale():
    store = MemoryChangeStore()
    dep = deployment(replicas=1, generation=3)
    apps = FakeApps([dep], [rs("productcatalogservice", 1, T0 - timedelta(days=1)),
                            rs("productcatalogservice", 2, T0, [container(image="img:v2")])])
    w = ChangeWatcher(apps, "boutique", store=store, clock=lambda: T0 + timedelta(minutes=1))
    assert w.poll() == 1  # revision 2; chu kỳ đầu không ghi scale (chỉ nhớ số replica)
    assert w.poll() == 0
    dep.spec.replicas, dep.metadata.generation = 2, 4
    assert w.poll() == 1
    assert [e.kind for e in store.list(T0 - timedelta(days=2), T0 + timedelta(hours=1))] == ["replicas", "image"]

    restarted = ChangeWatcher(apps, "boutique", store=store, clock=lambda: T0 + timedelta(minutes=2))
    assert restarted.poll() == 0  # khởi động lại: dedup_key trong sổ, không ghi trùng


def test_watcher_survives_proposal_errors():
    def broken():
        raise RuntimeError("db down")

    apps = FakeApps([deployment()], [rs("productcatalogservice", 1, T0), rs("productcatalogservice", 2, T0,
                                                                              restarted="2026-12-04T10:00:01Z")])
    store = MemoryChangeStore()
    assert ChangeWatcher(apps, "boutique", store=store, proposals=broken, clock=lambda: T0).poll() == 1


# ---------------- /context gộp ----------------
def test_merge_prefers_log_and_hides_own_hitl_rows():
    direct_same = Change(at=T0, kind="rollout", service="a", object="Deployment/a", message="Revision 2 (rollout restart)")
    direct_old = Change(at=T0 - timedelta(minutes=5), kind="image_change", service="b", object="Deployment/b",
                        message="Revision 4")
    log = [ChangeEvent(at=T0, source="hitl", service="a", kind="rollout", summary="Revision 2", ref="Proposal/p_1"),
           ChangeEvent(at=T0 + timedelta(seconds=30), source="cicd", service="erp", kind="other", summary="v2",
                       actor="ci")]
    own = Change(at=T0, kind="proposal_executed", service="a", object="Proposal/p_1", message="rollout_restart a")
    out = merge_changes({"k8s_replicasets": [direct_same, direct_old], "change_log": log, "proposals": [own]}, {"p_1"})
    assert direct_same not in out and direct_old in out and own in out
    [ext] = [c for c in out if c.source == "cicd"]
    assert ext.kind == "external_change" and ext.object == "cicd/erp" and "bởi ci" in ext.message
    # đề xuất của incident KHÁC vẫn hiện từ sổ
    out2 = merge_changes({"k8s_replicasets": [direct_same], "change_log": log[:1]}, set())
    assert [c.source for c in out2] == ["hitl"]


def test_hitl_match_is_tight_and_one_to_one():
    """Tình huống thật trên testing (26/11): revision 6 do đề xuất chạy (restartedAt ngay sau decided_at), revision 7
    là restart khác 10 giây sau khi đề xuất xong. Bản đầu (±60 giây) gán cả hai cho đề xuất."""
    p = proposal(decided=T0, finished=T0 + timedelta(seconds=26))
    items = [rs("productcatalogservice", 5, T0 - timedelta(days=5)),
             rs("productcatalogservice", 6, T0, restarted="2026-12-04T10:00:00.04Z"),
             rs("productcatalogservice", 7, T0 + timedelta(seconds=36), restarted="2026-12-04T10:00:36Z")]
    e6, e7 = revision_events(deployment(), items, [p], now=T0 + timedelta(minutes=5))
    assert (e6.source, e6.ref) == ("hitl", "Proposal/p_1")
    assert (e7.source, e7.ref) == ("k8s", None)
    # hai restart cùng nằm trong khoảng của một đề xuất: chỉ revision gần lúc duyệt nhất được gán
    both = [items[0], rs("productcatalogservice", 6, T0, restarted="2026-12-04T10:00:01Z"),
            rs("productcatalogservice", 7, T0, restarted="2026-12-04T10:00:20Z")]
    assert [e.source for e in revision_events(deployment(), both, [p], now=T0)] == ["hitl", "k8s"]


def test_scale_hitl_slack_follows_watcher_interval():
    p = proposal(action="scale", decided=T0, finished=T0 + timedelta(seconds=10))
    seen_late = T0 + timedelta(seconds=40)  # watcher 30 s thấy sau khi xong 30 s
    assert scale_event(deployment(), 1, 2, [p], now=seen_late, interval=timedelta(seconds=30)).source == "hitl"
    assert scale_event(deployment(), 1, 2, [p], now=seen_late, interval=timedelta(seconds=5)).source == "k8s"


def test_change_actor_and_note_annotations_from_replicaset():
    """G5-26.3: kịch bản deploy lỗi của nút F10 ghi người tiêm / ghi chú hoàn tác lên Deployment, controller chép xuống
    ReplicaSet; watcher dùng làm actor và nối ghi chú (đã làm sạch) vào summary. Không lộ giá trị env."""
    from src.services.change_log import ANN_CHANGE_ACTOR, ANN_CHANGE_NOTE

    base = rs("productcatalogservice", 1, T0 - timedelta(days=1))
    bad = rs("productcatalogservice", 2, T0, [container(env={"EXTRA_LATENCY": "400ms"})],
             annotations={ANN_CHANGE_ACTOR: "sre1"})
    undo = rs("productcatalogservice", 3, T0 + timedelta(minutes=10), annotations={
        ANN_CHANGE_ACTOR: "system", ANN_CHANGE_NOTE: "hoàn tác tự động\n\x1b[31mkhông phải nguyên nhân" + "x" * 500})
    e_bad, e_undo = revision_events(deployment(), [base, bad, undo], now=T0 + timedelta(minutes=11))
    assert (e_bad.actor, e_bad.kind) == ("sre1", "env") and "+EXTRA_LATENCY" in e_bad.summary
    assert "400ms" not in e_bad.summary and "(" not in e_bad.summary.split("EXTRA_LATENCY", 1)[1]
    assert e_undo.actor == "system" and "hoàn tác tự động" in e_undo.summary and "\n" not in e_undo.summary
    assert "\x1b" not in e_undo.summary and len(e_undo.summary) <= 500
    plain = revision_events(deployment(), [base, rs("productcatalogservice", 2, T0)], now=T0)
    assert plain[0].actor is None


def test_hitl_rollout_undo_is_attributed_to_proposal():
    """G5-27: rollout undo qua HITL dùng lại ReplicaSet của revision đích → `source=hitl`, không đổ lỗi cho chính nó."""
    good = rs("productcatalogservice", 4, T0 - timedelta(hours=1))
    bad = rs("productcatalogservice", 5, T0 - timedelta(minutes=5), [container(env={"EXTRA_LATENCY": "400ms"})])
    undone = rs("productcatalogservice", 6, T0 - timedelta(hours=1),
                annotations={"deployment.kubernetes.io/revision-history": "4"})
    p = proposal(action="rollout_undo", finished=T0 + timedelta(seconds=20))
    events = revision_events(deployment(), [good, bad, undone], [p], now=T0 + timedelta(seconds=60))
    assert [(e.revision, e.source) for e in events] == [("5", "k8s"), ("6", "hitl")]
    assert events[-1].ref == "Proposal/p_1" and "-EXTRA_LATENCY" in events[-1].summary


@pytest.mark.parametrize("p", [
    proposal(action="rollout_undo", target="cartservice"),
    proposal(action="rollout_undo", status="rejected"),
    proposal(action="rollout_undo", decided=T0 - timedelta(hours=1), finished=T0 - timedelta(minutes=50)),
    proposal(action="rollout_restart"),  # restart không bao giờ dùng lại ReplicaSet cũ
])
def test_reused_template_without_matching_undo_stays_k8s(p):
    reused = rs("productcatalogservice", 6, T0 - timedelta(hours=1),
                annotations={"deployment.kubernetes.io/revision-history": "4"})
    [e] = revision_events(deployment(), [rs("productcatalogservice", 5, T0 - timedelta(minutes=5)), reused], [p],
                          now=T0 + timedelta(seconds=30))
    assert e.source == "k8s"
