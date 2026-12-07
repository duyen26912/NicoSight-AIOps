"""Bối cảnh incident (G5-22): GET /incidents/{id}/context — ảnh hưởng, thay đổi gần đây (không chaos), độ phủ, cache."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import current_user
from src.config import Settings
from src.datasources.base import MetricSeries, Sample
from src.datasources.k8s_filters import is_chaos_event
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.main import app
from src.models.auth import User
from src.models.incident import Alert
from src.models.proposal import ProposalCreate
from src.services.incident_context import IncidentContextService, get_incident_context_service
from src.services.incident_service import IncidentService

T_A = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
NOW = T_A + timedelta(minutes=10)
SETTINGS = Settings(_env_file=None)


def _series(service, signal, before, after, step_s=60):
    pts = [Sample(T_A - timedelta(minutes=30) + timedelta(seconds=step_s * i), before) for i in range(30)]
    pts += [Sample(T_A + timedelta(seconds=step_s * i), after) for i in range(10)]
    return MetricSeries(service, signal, pts, query=f"aiops:{signal}{{service=\"{service}\"}}")


class FakeDS:
    def __init__(self, series=None, fail=None, delay=0.0):
        self.series = series if series is not None else [
            _series("frontend", "error_ratio", 0.01, 0.4),
            _series("frontend", "latency_p99_seconds", 0.2, 0.21),
            _series("frontend", "request_rate", 50, 49),
        ]
        self.fail, self.delay, self.calls = fail, delay, []

    def metrics(self, window, services=None):
        self.calls.append((window, services))
        if self.delay:
            time.sleep(self.delay)
        if self.fail:
            raise self.fail
        return self.series


def _meta(name, created, **kw):
    return Obj(name=name, creation_timestamp=created, annotations=kw.get("annotations"),
               owner_references=kw.get("owners"))


def pod(name, created, terminated=None, waiting=None, restarts=0):
    cs = Obj(name="server", restart_count=restarts,
             last_state=Obj(terminated=terminated), state=Obj(waiting=waiting))
    return Obj(metadata=_meta(name, created), status=Obj(container_statuses=[cs]))


def event(name, reason, at, type_="Warning", kind="Pod", api_version="v1", component="kubelet", count=1, message="m"):
    return Obj(involved_object=Obj(kind=kind, name=name, api_version=api_version), reason=reason, type=type_,
               count=count, message=message, last_timestamp=at, event_time=None, first_timestamp=None,
               source=Obj(component=component), reporting_component=None, metadata=Obj(creation_timestamp=at))


def rs(deploy, revision, created, image, restarted=None):
    tmpl_ann = {"kubectl.kubernetes.io/restartedAt": restarted} if restarted else None
    return Obj(metadata=_meta(f"{deploy}-{revision}abc", created,
                              annotations={"deployment.kubernetes.io/revision": str(revision)},
                              owners=[Obj(kind="Deployment", name=deploy)]),
               spec=Obj(template=Obj(metadata=Obj(annotations=tmpl_ann),
                                     spec=Obj(containers=[Obj(image=image)]))))


class FakeK8s:
    def __init__(self, pods=(), events=(), replicasets=(), fail=None):
        self.pods, self.events, self.replicasets, self.fail = list(pods), list(events), list(replicasets), fail
        self.namespaces = []

    def _items(self, ns, items):
        self.namespaces.append(ns)
        if self.fail:
            raise self.fail
        return Obj(items=items)

    def list_namespaced_pod(self, ns):
        return self._items(ns, self.pods)

    def list_namespaced_event(self, ns):
        return self._items(ns, self.events)

    def list_namespaced_replica_set(self, ns):
        return self._items(ns, self.replicasets)


class World:
    def __init__(self, ds=None, k8s=None, timeout_s=2.0, ttl_s=20.0):
        self.incidents = IncidentService()
        self.proposals = ProposalService(audit=AuditLog(), executor=FakeExecutor(),
                                         incidents=_IncidentServiceGateway(self.incidents), runner=lambda fn: fn())
        self.ds, self.k8s = ds or FakeDS(), k8s or FakeK8s()
        self.mono = [0.0]
        self.svc = IncidentContextService(
            self.incidents, self.proposals, settings=SETTINGS, datasource_factory=lambda: self.ds,
            k8s_factory=lambda: (self.k8s, self.k8s), clock=lambda: NOW, timeout_s=timeout_s, ttl_s=ttl_s,
            monotonic=lambda: self.mono[0])
        self.inc = self.incidents.ingest(Alert(source="alertmanager", dedup_key="fp", name="HighErrorRate",
                                               service="cartservice", starts_at=T_A)).incident.id


def test_impact_uses_entry_service_and_baseline_before_alert():
    w = World()
    ctx = w.svc.build(w.inc)
    assert ctx.alert_time == T_A and ctx.window_start == T_A - timedelta(minutes=30) and ctx.window_end == NOW
    assert ctx.impact_services == ["frontend"] and w.ds.calls[0][1] == ["frontend"]
    by = {s.signal: s for s in ctx.impact}
    assert [s.signal for s in ctx.impact] == ["error_ratio", "latency_p99_seconds", "request_rate"]
    err = by["error_ratio"]
    assert (err.baseline, err.current, err.level) == (0.01, 0.4, 2) and err.ratio == 40.0
    assert by["latency_p99_seconds"].level == 0 and by["request_rate"].level == 0
    assert err.query and len(err.points) == 40
    assert not ctx.partial and all(c.ok for c in ctx.coverage)
    assert set(w.k8s.namespaces) == {"boutique"}
    assert ctx.untraced == ["cartservice"]  # service có alert không có trace của chính nó


def test_changes_pods_events_replicasets_and_proposals_without_chaos():
    in_w, old = T_A + timedelta(minutes=2), T_A - timedelta(hours=5)
    k8s = FakeK8s(
        pods=[
            pod("cartservice-6d9f7c8b4-abcde", old, restarts=3,
                terminated=Obj(reason="OOMKilled", exit_code=137, finished_at=in_w)),
            pod("adservice-5c8d9f7b6-fghij", in_w),  # pod mới
            pod("emailservice-7b8c9d6f5-klmno", old, restarts=9,  # kết thúc từ lâu: không phải thay đổi
                terminated=Obj(reason="Error", exit_code=1, finished_at=old)),
            pod("paymentservice-7b8c9d6f5-pqrst", old, waiting=Obj(reason="CrashLoopBackOff", message="back-off")),
        ],
        events=[
            event("cartservice-6d9f7c8b4-abcde", "BackOff", in_w, count=2),
            event("cartservice-6d9f7c8b4-abcde", "BackOff", in_w + timedelta(minutes=1), count=3),
            event("frontend-6b7c8d9f5-uvwxy", "Unhealthy", in_w),
            event("cartservice-6d9f7c8b4-abcde", "Pulled", in_w, type_="Normal"),
            event("pod-kill-cart", "Applied", in_w, kind="PodChaos", api_version="chaos-mesh.org/v1alpha1"),
            event("x", "Failed", in_w, component="chaos-controller-manager"),
            event("frontend-6b7c8d9f5-uvwxy", "Unhealthy", old),  # ngoài cửa sổ
        ],
        replicasets=[
            rs("frontend", 1, old, "frontend:v0.10.7"),
            rs("frontend", 2, in_w, "frontend:v0.10.8"),
            rs("checkoutservice", 1, old, "checkout:v1"),
            rs("checkoutservice", 2, in_w, "checkout:v1", restarted="2026-12-02T10:02:00Z"),
            rs("currencyservice", 1, in_w, "currency:v1"),  # revision đầu = cài app
        ],
    )
    w = World(k8s=k8s)
    p = w.proposals.create(w.inc, ProposalCreate(action="rollout_restart", target="cartservice"), "sre1", "sre")
    w.proposals.submit(p.id, "sre1", "sre")
    w.proposals.approve(p.id, "lead1", "lead")
    ctx = w.svc.build(w.inc)
    kinds = {(c.kind, c.service) for c in ctx.changes}
    assert {("oom_killed", "cartservice"), ("pod_created", "adservice"), ("crash_loop", "paymentservice"),
            ("k8s_warning", "cartservice"), ("k8s_warning", "frontend"), ("image_change", "frontend"),
            ("rollout", "checkoutservice"), ("proposal_executed", "cartservice")} <= kinds
    assert not any(c.service in ("emailservice", "currencyservice") for c in ctx.changes)
    text = " ".join(c.object + c.message for c in ctx.changes).lower()
    assert "chaos" not in text and "applied" not in text
    backoff = next(c for c in ctx.changes if c.message.startswith("BackOff"))
    assert backoff.count == 5 and backoff.at == in_w + timedelta(minutes=1)
    assert "v0.10.7 → frontend:v0.10.8" in next(c for c in ctx.changes if c.kind == "image_change").message
    assert "rollout restart" in next(c for c in ctx.changes if c.kind == "rollout").message
    assert [c.at for c in ctx.changes] == sorted((c.at for c in ctx.changes), reverse=True)
    oom = next(c for c in ctx.changes if c.kind == "oom_killed")
    assert oom.count == 1 and "tổng 3 lần restart" in oom.message  # restart_count cả đời pod không phải số lần trong cửa sổ


def test_failed_and_slow_sources_give_partial_result():
    w = World(ds=FakeDS(delay=1.0), k8s=FakeK8s(fail=RuntimeError("403 forbidden")), timeout_s=0.3)
    ctx = w.svc.build(w.inc)
    cov = {c.source: c for c in ctx.coverage}
    assert ctx.partial and ctx.impact == [] and ctx.changes == []
    assert "quá" in cov["prometheus"].detail and "403" in cov["k8s_events"].detail
    assert cov["proposals"].ok


def test_empty_prometheus_is_noted():
    ctx = World(ds=FakeDS(series=[])).svc.build(World().inc)  # incident khác World: None
    assert ctx is None
    w = World(ds=FakeDS(series=[]))
    ctx = w.svc.build(w.inc)
    prom = next(c for c in ctx.coverage if c.source == "prometheus")
    assert prom.ok and "không có dữ liệu" in prom.detail and not ctx.partial


def test_cache_for_ttl():
    w = World()
    first = w.svc.build(w.inc)
    w.mono[0] = 19.0
    assert w.svc.build(w.inc) is first and len(w.ds.calls) == 1
    w.mono[0] = 21.0
    assert w.svc.build(w.inc) is not first and len(w.ds.calls) == 2


def test_resolved_incident_window_stops_after_resolve():
    w = World()
    w.incidents.ingest(Alert(source="alertmanager", dedup_key="fp", name="HighErrorRate", service="cartservice",
                             status="resolved"), action="resolve")
    inc = w.incidents.get_incident(w.inc)
    w.svc.clock = lambda: inc.resolved_at + timedelta(days=1)
    ctx = w.svc.build(w.inc)
    assert ctx.window_end == min(inc.resolved_at + timedelta(minutes=5), T_A + timedelta(minutes=90))


@pytest.mark.parametrize(("ev", "chaos"), [
    (event("p", "Killing", NOW), False),
    (event("pc", "Applied", NOW, kind="PodChaos", api_version="chaos-mesh.org/v1alpha1"), True),
    (event("p", "Failed", NOW, component="chaos-controller-manager"), True),
    (Obj(involved_object=Obj(kind="Pod", name="p"), reason="x"), False),  # object thiếu api_version / source
])
def test_is_chaos_event(ev, chaos):
    assert is_chaos_event(ev) is chaos


# ---------------- API ----------------
@pytest.fixture
async def api():
    w = World()
    app.dependency_overrides[get_incident_context_service] = lambda: w.svc
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, w
    app.dependency_overrides.clear()


async def test_context_endpoint(api):
    ac, w = api
    assert (await ac.get(f"/api/v1/incidents/{w.inc}/context")).status_code == 401
    app.dependency_overrides[current_user] = lambda: User(username="sre1", role="sre")
    r = await ac.get(f"/api/v1/incidents/{w.inc}/context")
    assert r.status_code == 200 and r.json()["impact_services"] == ["frontend"]
    r = await ac.get("/api/v1/incidents/inc-khongco/context")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_snapshot_changes_fill_in_deleted_pods_g6_17():
    """G6-17 (F): container kết thúc trong cửa sổ theo ảnh chụp pod của RCA; ngoài cửa sổ / không có ảnh chụp thì bỏ."""
    from src.datasources.base import TimeWindow
    from src.models.incident import IncidentDetail
    from src.models.rca import Evidence, RCAResult
    from src.services.incident_context import snapshot_changes

    t0 = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    w = TimeWindow(t0, t0 + timedelta(minutes=30))

    def pod_ev(i, at, reason="OOMKilled"):
        return Evidence(id=f"l-{i}", source="logs", service="cartservice", text="Pod …",
                        ref={"tool": "k8s.pods", "pod": f"cart-{i}",
                             "snapshot": {"last_terminated_reason": reason, "last_terminated_at": at, "restarts": 2}})

    rca = RCAResult.model_construct(evidence=[
        pod_ev(1, (t0 + timedelta(minutes=5)).isoformat()),
        pod_ev(2, (t0 - timedelta(hours=2)).isoformat()),
        pod_ev(3, (t0 + timedelta(minutes=6)).isoformat(), reason="Error"),
        Evidence(id="l-4", source="logs", service="cartservice", text="x", ref={"tool": "k8s.pods", "pod": "cart-4"}),
    ])
    inc = IncidentDetail.model_construct(rca=rca)
    out = snapshot_changes(inc, w)
    assert [(c.object, c.kind, c.source) for c in out] == [
        ("Pod/cart-1", "oom_killed", "snapshot"), ("Pod/cart-3", "container_restart", "snapshot")]
    assert "[l-1]" in out[0].message
    assert snapshot_changes(IncidentDetail.model_construct(rca=None), w) == []
