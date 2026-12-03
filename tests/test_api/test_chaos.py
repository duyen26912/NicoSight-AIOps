"""MVP-09: nút tạo sự cố — 7 kịch bản an toàn, 1 sự cố / lúc, cooldown 5 phút, tự xoá 10 phút, reset chỉ lead."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import current_user
from src.main import app
from src.models.auth import User
from src.models.chaos import ORIGINAL_SCENARIOS
from src.services.chaos import (
    ANN_CHANGE_ACTOR,
    ANN_CHANGE_NOTE,
    LABEL_FAULT_ID,
    LABEL_ID,
    MANIFEST_DIR,
    ChaosService,
    InMemoryAppsApi,
    InMemoryChaosApi,
    get_chaos_service,
    load_manifest,
)

SRE1, SRE2, LEAD = User(username="sre1", role="sre"), User(username="sre2", role="sre"), User(username="lead1", role="lead")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


class Env:
    def __init__(self, tmp_path):
        self.k8s = InMemoryChaosApi()
        self.apps = InMemoryAppsApi()
        self.clock = Clock()
        self.audit: list[tuple] = []
        self.labels = tmp_path / "labels.jsonl"
        self.svc = ChaosService(self.k8s, apps_api=self.apps, labels_path=self.labels, clock=self.clock,
                                schedule_reap=False, audit=lambda *a: self.audit.append(a))
        self.user = SRE1


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    app.dependency_overrides[current_user] = lambda: e.user
    app.dependency_overrides[get_chaos_service] = lambda: e.svc
    yield e
    app.dependency_overrides.clear()


@pytest.fixture
async def api(env):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ---------------- manifest an toàn ----------------
@pytest.mark.parametrize("scenario", [s.id for s in ORIGINAL_SCENARIOS])  # deploy lỗi (G5-26.3) không có manifest
def test_every_manifest_targets_only_boutique(scenario):
    doc = load_manifest(scenario)
    assert doc["metadata"]["namespace"] == "boutique"


def test_manifest_touching_other_namespace_is_rejected(tmp_path):
    bad = (MANIFEST_DIR / "cart-pod-kill.yaml").read_text().replace("namespaces: [boutique]", "namespaces: [boutique, aiops]")
    (tmp_path / "cart-pod-kill.yaml").write_text(bad)
    with pytest.raises(ValueError, match="namespace"):
        load_manifest("cart-pod-kill", tmp_path)


# ---------------- luồng chính ----------------
async def test_inject_creates_labelled_object_and_writes_label_first(api, env):
    r = await api.post("/api/v1/chaos", json={"scenario": "payment-memory-leak"})
    assert r.status_code == 202
    run = r.json()
    assert run["target"] == "paymentservice" and run["fault_type"] == "mem" and run["started_by"] == "sre1"
    assert run["expires_at"] == "2026-11-20T02:10:00Z"
    [(plural, name)] = env.k8s.objects
    obj = env.k8s.objects[(plural, name)]
    assert plural == "schedules" and name.startswith("payment-memory-leak-")
    assert obj["metadata"]["labels"][LABEL_ID] == run["id"]
    label = json.loads(env.labels.read_text().strip())
    assert label["scenario"] == "payment-memory-leak" and label["target"] == "paymentservice"
    assert env.audit[-1][:4] == ("sre1", "chaos.inject", "payment-memory-leak", "ok")

    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"]["id"] == run["id"] and status["cooldown_until"] == "2026-11-20T02:05:00Z"


async def test_only_one_chaos_at_a_time(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    env.user = SRE2
    r = await api.post("/api/v1/chaos", json={"scenario": "productcatalog-delay"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHAOS_ALREADY_RUNNING"
    assert env.audit[-1][3] == "blocked" and len(env.k8s.objects) == 1


async def test_chaos_created_outside_dashboard_also_blocks(api, env):
    env.k8s.objects[("networkchaos", "productcatalog-delay")] = {
        "metadata": {"name": "productcatalog-delay"}, "status": {"experiment": {"desiredPhase": "Run"}}}
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 409 and "NetworkChaos/productcatalog-delay" in r.json()["error"]["message"]


async def test_finished_foreign_chaos_does_not_block(api, env):
    env.k8s.objects[("podchaos", "old")] = {"metadata": {"name": "old"}, "status": {"experiment": {"desiredPhase": "Stop"}}}
    assert (await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})).status_code == 202


async def test_cooldown_is_per_account(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    env.clock.advance(minutes=10)  # sự cố đã tự xoá, nhưng cooldown của sre1 đã qua → được tiêm lại
    assert (await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})).status_code == 202
    env.clock.advance(minutes=10, seconds=1)
    env.k8s.objects.clear()
    assert (await api.post("/api/v1/chaos", json={"scenario": "currency-cpu-stress"})).status_code == 202
    # sự cố hết hạn sớm nhờ reset, sre1 vẫn trong cooldown
    env.user = LEAD
    await api.post("/api/v1/chaos/reset")
    env.user = SRE1
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "CHAOS_COOLDOWN"
    env.user = SRE2  # tài khoản khác không bị ảnh hưởng
    assert (await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})).status_code == 202


async def test_chaos_is_removed_after_ten_minutes(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "productcatalog-delay"})
    env.clock.advance(minutes=9, seconds=59)
    assert (await api.get("/api/v1/chaos")).json()["active"] is not None
    env.clock.advance(seconds=1)
    assert (await api.get("/api/v1/chaos")).json()["active"] is None
    assert env.k8s.objects == {}
    assert env.audit[-1][:2] == ("system", "chaos.expire")


def test_orphan_left_by_a_restarted_backend_is_reaped(env):
    old = (env.clock.now - timedelta(minutes=11)).strftime("%Y-%m-%dT%H:%M:%SZ")
    env.k8s.objects[("podchaos", "cart-pod-kill-dead")] = {
        "metadata": {"name": "cart-pod-kill-dead", "labels": {LABEL_ID: "ch_dead"}, "creationTimestamp": old}}
    env.svc.reap()
    assert env.k8s.objects == {}


# ---------------- đồng bộ với cluster (make chaos-clear, make chaos-*, backend restart) ----------------
async def test_chaos_deleted_outside_dashboard_is_cleared(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    env.k8s.objects.clear()  # make chaos-clear / kubectl delete
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"] is None and status["external"] == []
    assert env.audit[-1][:4] == ("system", "chaos.clear_external", "cart-pod-kill", "ok")
    env.user = SRE2  # không còn bị chặn 409
    assert (await api.post("/api/v1/chaos", json={"scenario": "currency-cpu-stress"})).status_code == 202


async def test_chaos_created_by_make_is_shown_as_external(api, env):
    env.k8s.objects[("networkchaos", "productcatalog-delay")] = {
        "metadata": {"name": "productcatalog-delay"}, "status": {"experiment": {"desiredPhase": "Run"}}}
    env.k8s.objects[("schedules", "payment-memory-leak")] = {"metadata": {"name": "payment-memory-leak"}}
    env.k8s.objects[("stresschaos", "payment-memory-leak-x")] = {  # con của Schedule: không tính riêng
        "metadata": {"name": "payment-memory-leak-x", "ownerReferences": [{"kind": "Schedule"}]},
        "status": {"experiment": {"desiredPhase": "Run"}}}
    env.k8s.objects[("podchaos", "old")] = {"metadata": {"name": "old"}, "status": {"experiment": {"desiredPhase": "Stop"}}}
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"] is None
    assert sorted(status["external"]) == ["NetworkChaos/productcatalog-delay", "Schedule/payment-memory-leak"]
    del env.k8s.objects[("networkchaos", "productcatalog-delay")], env.k8s.objects[("schedules", "payment-memory-leak")]
    assert (await api.get("/api/v1/chaos")).json()["external"] == []


async def test_restarted_backend_rebuilds_active_run_and_cooldown(api, env, tmp_path):
    run = (await api.post("/api/v1/chaos", json={"scenario": "productcatalog-delay"})).json()
    env.clock.advance(minutes=2)
    # backend restart: service mới, cùng cluster
    env.svc = ChaosService(env.k8s, labels_path=env.labels, clock=env.clock, schedule_reap=False,
                           audit=lambda *a: env.audit.append(a))
    app.dependency_overrides[get_chaos_service] = lambda: env.svc
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"]["id"] == run["id"] and status["active"]["started_by"] == "sre1"
    assert status["active"]["expires_at"] == run["expires_at"]
    assert status["cooldown_until"] == "2026-11-20T02:05:00Z"
    env.user = SRE2
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHAOS_ALREADY_RUNNING"
    env.clock.advance(minutes=8)  # hết 10 phút: service mới vẫn tự xoá
    assert (await api.get("/api/v1/chaos")).json()["active"] is None and env.k8s.objects == {}


async def test_run_is_finished_when_chaos_mesh_stops_but_still_blocks(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "recommendation-pod-failure"})
    assert (await api.get("/api/v1/chaos")).json()["active"]["status"] == "running"
    [obj] = env.k8s.objects.values()
    obj["status"] = {"experiment": {"desiredPhase": "Stop"}}  # hết duration 3m
    assert (await api.get("/api/v1/chaos")).json()["active"]["status"] == "finished"
    env.user = SRE2
    assert (await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})).status_code == 409


async def test_reset_only_team_lead_and_clears_everything(api, env):
    await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    env.k8s.objects[("networkchaos", "tu-make")] = {"metadata": {"name": "tu-make"}}
    r = await api.post("/api/v1/chaos/reset")
    assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"
    assert env.audit[-1][3] == "blocked"
    env.user = LEAD
    r = await api.post("/api/v1/chaos/reset")
    assert r.status_code == 200 and r.json()["active"] is None
    assert env.k8s.objects == {}


async def test_api_server_failure_is_502_and_audited(api, env):
    def boom(*a, **kw):
        raise PermissionError("forbidden")

    env.k8s.create_namespaced_custom_object = boom
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 502 and r.json()["error"]["code"] == "CHAOS_INJECT_FAILED"
    assert env.audit[-1][3] == "error"
    assert (await api.get("/api/v1/chaos")).json()["active"] is None


async def test_requires_login(env):
    app.dependency_overrides.pop(current_user)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert env.k8s.objects == {}


# ---------------- G5-26.3: kịch bản deploy lỗi ----------------
PC = "productcatalogservice"
BAD = "productcatalog-bad-deploy"


def _env_names(env) -> list[str]:
    return [e["name"] for e in env.apps.objects[PC]["spec"]["template"]["spec"]["containers"][0]["env"]]


async def test_bad_deploy_patches_env_not_chaos_mesh(api, env):
    r = await api.post("/api/v1/chaos", json={"scenario": BAD})
    assert r.status_code == 202, r.text
    run = r.json()
    assert (run["target"], run["fault_type"]) == (PC, "delay")
    assert env.k8s.objects == {}  # không object Chaos Mesh nào
    assert _env_names(env) == ["PORT", "EXTRA_LATENCY"]  # thêm 1 biến, giữ biến cũ
    meta = env.apps.objects[PC]["metadata"]
    assert meta["labels"][LABEL_FAULT_ID] == run["id"]
    name, body = env.apps.patches[0]
    assert name == PC and body["metadata"]["annotations"][ANN_CHANGE_ACTOR] == "sre1"
    text = json.dumps(body)
    assert "chaos" not in text.lower()  # trông như một deploy thật
    label = json.loads(env.labels.read_text().splitlines()[-1])  # nhãn ghi trước khi tiêm
    assert label["scenario"] == BAD and label["target"] == PC
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"]["id"] == run["id"] and status["active"]["status"] == "running"
    # controller đã chép annotation xuống ReplicaSet → gỡ khỏi Deployment
    assert ANN_CHANGE_ACTOR not in env.apps.objects[PC]["metadata"]["annotations"]


async def test_bad_deploy_reverts_after_10_minutes_with_system_actor(api, env):
    await api.post("/api/v1/chaos", json={"scenario": BAD})
    env.clock.advance(minutes=10)
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"] is None
    assert _env_names(env) == ["PORT"]
    assert not any(k.startswith("aiops.itops03/fault") for k in env.apps.objects[PC]["metadata"]["labels"])
    [revert] = [b for _, b in env.apps.patches if "$patch" in json.dumps(b)]
    assert revert["metadata"]["annotations"][ANN_CHANGE_ACTOR] == "system"
    assert "không phải nguyên nhân" in revert["metadata"]["annotations"][ANN_CHANGE_NOTE]
    assert env.audit[-1][:4] == ("system", "chaos.expire", BAD, "ok")
    await api.get("/api/v1/chaos")  # lần đối chiếu sau: controller đã xử lý → gỡ annotation khỏi Deployment
    assert ANN_CHANGE_ACTOR not in env.apps.objects[PC]["metadata"]["annotations"]


async def test_bad_deploy_blocks_other_scenarios_and_reset_reverts(api, env):
    await api.post("/api/v1/chaos", json={"scenario": BAD})
    env.user = SRE2
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHAOS_ALREADY_RUNNING"
    env.user = LEAD
    assert (await api.post("/api/v1/chaos/reset")).json()["active"] is None
    assert _env_names(env) == ["PORT"]
    assert env.audit[-1][:2] == ("lead1", "chaos.reset") and "deploy/productcatalogservice" in env.audit[-1][4]["deleted"]


async def test_bad_deploy_env_set_outside_dashboard_is_external(api, env):
    env.apps.patch_namespaced_deployment(PC, "boutique", {"spec": {"template": {"spec": {"containers": [
        {"name": "server", "env": [{"name": "EXTRA_LATENCY", "value": "1s"}]}]}}}})
    status = (await api.get("/api/v1/chaos")).json()
    assert status["external"] == [f"Deployment/{PC}"]
    r = await api.post("/api/v1/chaos", json={"scenario": "cart-pod-kill"})
    assert r.status_code == 409
    env.user = LEAD
    await api.post("/api/v1/chaos/reset")
    assert _env_names(env) == ["PORT"] and (await api.get("/api/v1/chaos")).json()["external"] == []


async def test_bad_deploy_survives_backend_restart(api, env):
    run = (await api.post("/api/v1/chaos", json={"scenario": BAD})).json()
    env.clock.advance(minutes=3)
    env.svc = ChaosService(env.k8s, apps_api=env.apps, labels_path=env.labels, clock=env.clock, schedule_reap=False,
                           audit=lambda *a: env.audit.append(a))
    app.dependency_overrides[get_chaos_service] = lambda: env.svc
    status = (await api.get("/api/v1/chaos")).json()
    assert status["active"]["id"] == run["id"] and status["active"]["started_by"] == "sre1"
    assert status["active"]["expires_at"] == run["expires_at"]
    env.clock.advance(minutes=7)
    assert (await api.get("/api/v1/chaos")).json()["active"] is None and _env_names(env) == ["PORT"]


async def test_bad_deploy_patch_failure_is_502(api, env):
    def forbidden(*a, **kw):
        raise PermissionError("forbidden")

    env.apps.patch_namespaced_deployment = forbidden
    r = await api.post("/api/v1/chaos", json={"scenario": BAD})
    assert r.status_code == 502 and r.json()["error"]["code"] == "CHAOS_INJECT_FAILED"
    assert (await api.get("/api/v1/chaos")).json()["active"] is None
