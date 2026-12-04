"""Nút tạo sự cố cho giám khảo (F10, MVP-09) — tiêm chaos bằng SA chaos-injector.

File DUY NHẤT được dùng danh tính chaos-injector (luật 3, tests/test_sa_isolation.py).

- Chỉ 7 kịch bản của `infra/manifests/chaos-examples/` (`models/chaos.py: CHAOS_SCENARIOS`). Mỗi manifest
  được kiểm khi nạp: kind thuộc Chaos Mesh, mọi namespace nhắc tới đều là `boutique`.
- Mỗi lúc 1 sự cố (409 CHAOS_ALREADY_RUNNING), kể cả sự cố tạo ngoài dashboard (`make chaos-*`).
- Mỗi tài khoản 1 lần / 5 phút (429 CHAOS_COOLDOWN). Tự xoá sau 10 phút. Reset chỉ Team Lead (403).
- Nhãn (kịch bản, service, loại lỗi, thời điểm) được ghi vào `CHAOS_LABELS_PATH` TRƯỚC khi tiêm
  (luật: nhãn live viết trước khi inject), để đo detection / diagnosis (track C).
- Object do dashboard tạo mang label `aiops.itops03/chaos-id`; tên = tên manifest + hậu tố, nên không
  đụng object của `make chaos-*`.
- Cluster là nguồn sự thật: mỗi lần đọc trạng thái / tiêm, `_sync()` đối chiếu `_active` với object thật trong
  `boutique`. Object bị xoá ngoài dashboard (`make chaos-clear`, kubectl) → bỏ sự cố; backend restart → dựng lại
  sự cố từ label + annotation; sự cố tạo bằng `make chaos-*` hiện trong `ChaosStatus.external`; hết `duration`
  của Chaos Mesh → `status=finished` (vẫn khoá tới hạn 10 phút).

Kịch bản deploy lỗi (G5-26.3, `kind="deploy"`): không tạo object Chaos Mesh mà patch Deployment thật (thêm một biến env
trong `DEPLOY_FAULTS`) → rollout mới, watcher ghi vào sổ thay đổi như một deploy bình thường. Quyền: `chaos-injector`
chỉ get / patch đúng Deployment trong `DEPLOY_FAULTS` (RBAC `resourceNames`). Dấu vết của dashboard là **label** trên
Deployment (`aiops.itops03/fault-*`; label của Deployment không chép xuống ReplicaSet / pod, không chứa chữ "chaos");
người tiêm / người hoàn tác ghi vào annotation `aiops.itops03/change-actor` / `change-note` mà controller chép xuống
ReplicaSet mới → watcher đọc làm actor của revision (lần hoàn tác ghi rõ không phải nguyên nhân). Annotation được gỡ
khỏi Deployment khi controller đã xử lý xong (để rollout sau không bị gán nhầm người). Hết 10 phút / reset → bỏ biến env.
Env lỗi đã bị gỡ ngoài dashboard (rollout undo qua HITL, G5-27) → gỡ label, sự cố coi như đã xoá ngoài dashboard.

Chỉ khi app profile bật `chaos` (G4-20: `online-boutique` có, `generic` không → tiêm bị chặn 403).

`CHAOS_MODE=fake` (mặc định) dùng `InMemoryChaosApi`: không chạm cluster, cho dev dashboard và test.
Chỉ môi trường deploy đặt `CHAOS_MODE=k8s` (kubeconfig_chaos_injector).
"""

from __future__ import annotations

import copy
import json
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from src.app_profile import allowed_namespace, get_profile
from src.config import get_settings
from src.models.auth import User
from src.models.chaos import (
    CHAOS_COOLDOWN_MINUTES,
    CHAOS_SCENARIOS,
    CHAOS_TTL_MINUTES,
    ChaosRun,
    ChaosScenario,
    ChaosStatus,
)
from src.services.change_log import ANN_CHANGE_ACTOR, ANN_CHANGE_NOTE  # watcher đọc trên ReplicaSet

logger = logging.getLogger("itops.services.chaos")

GROUP, VERSION = "chaos-mesh.org", "v1alpha1"
PLURALS: dict[str, str] = {
    "PodChaos": "podchaos",
    "NetworkChaos": "networkchaos",
    "StressChaos": "stresschaos",
    "IOChaos": "iochaos",
    "HTTPChaos": "httpchaos",
    "TimeChaos": "timechaos",
    "Schedule": "schedules",
}
LABEL_ID = "aiops.itops03/chaos-id"
LABEL_SCENARIO = "aiops.itops03/scenario"
ANN_STARTED_BY = "aiops.itops03/started-by"
ANN_STARTED_AT = "aiops.itops03/started-at"
MANIFEST_DIR = Path(__file__).resolve().parents[2] / "infra" / "manifests" / "chaos-examples"

# ----- kịch bản deploy lỗi (G5-26.3) -----
LABEL_FAULT_ID = "aiops.itops03/fault-id"
LABEL_FAULT_SCENARIO = "aiops.itops03/fault-scenario"
LABEL_FAULT_BY = "aiops.itops03/fault-by"
LABEL_FAULT_AT = "aiops.itops03/fault-at"  # epoch giây (giá trị label không được có ":")
FAULT_LABELS = (LABEL_FAULT_ID, LABEL_FAULT_SCENARIO, LABEL_FAULT_BY, LABEL_FAULT_AT)
REVERT_NOTE = "hoàn tác tự động cấu hình của bản deploy trước, không phải nguyên nhân sự cố"
DEPLOY = "deploy"  # "plural" giả trong danh sách object của một sự cố


@dataclass(frozen=True)
class DeployFault:
    deployment: str
    container: str
    env: dict[str, str]


# 400ms mỗi lệnh gọi ListProducts / GetProduct / SearchProducts (productcatalogservice v0.10.7 đọc EXTRA_LATENCY một
# lần lúc khởi động; health check không bị chậm nên rollout xong bình thường). Cùng độ trễ với productcatalog-delay.
DEPLOY_FAULTS: dict[str, DeployFault] = {
    "productcatalog-bad-deploy": DeployFault("productcatalogservice", "server", {"EXTRA_LATENCY": "400ms"}),
}

AuditFn = Callable[[str, str, str | None, str, dict], None]  # actor, action, target, outcome, detail


def utcnow() -> datetime:
    return datetime.now(UTC)


class ChaosError(Exception):
    """Lỗi nghiệp vụ; route đổi sang ApiError(status, code, message)."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _log_audit(actor: str, action: str, target: str | None, outcome: str, detail: dict) -> None:
    """Mặc định: ghi vào audit log hash chain chung (`hitl/audit.py`, MVP-06)."""
    from src.hitl.audit import audit_fn

    audit_fn(actor, action, target, outcome, detail)


# ---------------- manifest ----------------
def _namespaces_in(node: Any) -> list[str]:
    """Mọi giá trị namespace / namespaces xuất hiện ở bất kỳ độ sâu nào của manifest."""
    found: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "namespace" and isinstance(v, str):
                found.append(v)
            elif k == "namespaces" and isinstance(v, list):
                found.extend(str(x) for x in v)
            else:
                found.extend(_namespaces_in(v))
    elif isinstance(node, list):
        for x in node:
            found.extend(_namespaces_in(x))
    return found


def load_manifest(scenario_id: str, manifest_dir: Path = MANIFEST_DIR) -> dict:
    path = manifest_dir / f"{scenario_id}.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    kind = doc.get("kind")
    if doc.get("apiVersion") != f"{GROUP}/{VERSION}" or kind not in PLURALS:
        raise ValueError(f"{path.name}: không phải object Chaos Mesh hợp lệ ({doc.get('apiVersion')}, {kind})")
    namespaces = _namespaces_in(doc)
    allowed = allowed_namespace()
    if not namespaces or any(ns != allowed for ns in namespaces):
        raise ValueError(f"{path.name}: chỉ được nhắm namespace {allowed}, thấy {sorted(set(namespaces))}")
    return doc


# ---------------- API giả trong bộ nhớ (CHAOS_MODE=fake, test) ----------------
class InMemoryChaosApi:
    """Cùng chữ ký các hàm CustomObjectsApi mà ChaosService dùng."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict] = {}  # (plural, name) → object

    def create_namespaced_custom_object(self, group, version, namespace, plural, body):
        key = (plural, body["metadata"]["name"])
        if key in self.objects:
            raise ChaosError(409, "CHAOS_INJECT_FAILED", f"{key[1]} đã tồn tại")
        obj = copy.deepcopy(body)
        obj["metadata"]["creationTimestamp"] = utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        self.objects[key] = obj
        return obj

    def list_namespaced_custom_object(self, group, version, namespace, plural, label_selector=None):
        items = [o for (p, _), o in self.objects.items() if p == plural]
        if label_selector:
            key = label_selector.split("=")[0]
            items = [o for o in items if key in (o["metadata"].get("labels") or {})]
        return {"items": copy.deepcopy(items)}

    def delete_namespaced_custom_object(self, group, version, namespace, plural, name):
        self.objects.pop((plural, name), None)


class InMemoryAppsApi:
    """Deployment giả (dict theo dạng JSON của API) cho `CHAOS_MODE=fake` và test; patch kiểu strategic merge tối thiểu:
    label / annotation (None = xoá), env theo tên trong container theo tên (`$patch: delete` = xoá)."""

    def __init__(self, deployments: list[str] | None = None) -> None:
        names = deployments if deployments is not None else sorted({f.deployment for f in DEPLOY_FAULTS.values()})
        self.objects: dict[str, dict] = {}
        for name in names:
            container = next((f.container for f in DEPLOY_FAULTS.values() if f.deployment == name), "server")
            self.objects[name] = {
                "metadata": {"name": name, "labels": {"app": name}, "annotations": {}, "generation": 1},
                "spec": {"template": {"spec": {"containers": [{"name": container, "env": [{"name": "PORT", "value": "3550"}]}]}}},
                "status": {"observedGeneration": 1}}
        self.patches: list[tuple[str, dict]] = []

    def read_namespaced_deployment(self, name, namespace):
        if name not in self.objects:
            raise ChaosError(404, "NOT_FOUND", f"deployment {name} không có")
        return copy.deepcopy(self.objects[name])

    def patch_namespaced_deployment(self, name, namespace, body, **_kw):
        obj = self.objects[name]
        self.patches.append((name, copy.deepcopy(body)))
        meta = body.get("metadata") or {}
        for field in ("labels", "annotations"):
            for k, v in (meta.get(field) or {}).items():
                if v is None:
                    obj["metadata"][field].pop(k, None)
                else:
                    obj["metadata"][field][k] = v
        template_changed = False
        for c_patch in (((body.get("spec") or {}).get("template") or {}).get("spec") or {}).get("containers", []):
            c = next(x for x in obj["spec"]["template"]["spec"]["containers"] if x["name"] == c_patch["name"])
            for e in c_patch.get("env", []):
                before = list(c["env"])
                c["env"] = [x for x in c["env"] if x["name"] != e["name"]]
                if e.get("$patch") != "delete":
                    c["env"].append({"name": e["name"], "value": e["value"]})
                template_changed |= before != c["env"]
        if template_changed:
            obj["metadata"]["generation"] += 1
            obj["status"]["observedGeneration"] = obj["metadata"]["generation"]  # controller giả xử lý ngay
        return copy.deepcopy(obj)


# ---------------- service ----------------
class ChaosService:
    def __init__(
        self,
        api=None,
        *,
        apps_api=None,
        manifest_dir: Path = MANIFEST_DIR,
        labels_path: str | Path | None = None,
        audit: AuditFn | None = None,
        clock: Callable[[], datetime] = utcnow,
        schedule_reap: bool = True,
    ):
        self._api = api
        # API Chaos Mesh giả → Deployment cũng giả (dev dashboard, test), không bao giờ chạm cluster thật.
        self._apps = apps_api if apps_api is not None else (InMemoryAppsApi() if isinstance(api, InMemoryChaosApi) else None)
        self.manifest_dir = manifest_dir
        self.labels_path = Path(labels_path or get_settings().chaos_labels_path)
        self.audit = audit or _log_audit
        self.clock = clock
        self.schedule_reap = schedule_reap
        self._lock = threading.RLock()
        self._active: tuple[ChaosRun, list[tuple[str, str]]] | None = None  # run, [(plural, name)]
        self._last_by_user: dict[str, datetime] = {}
        self._scenarios: dict[str, ChaosScenario] = {s.id: s for s in CHAOS_SCENARIOS}

    @property
    def api(self):
        if self._api is None:
            from kubernetes import client

            from src.services.k8s import api_client

            # Không rơi về token trong cluster của pod (rca-reader): thiếu kubeconfig là lỗi.
            self._api = client.CustomObjectsApi(api_client(get_settings().kubeconfig_chaos_injector))
        return self._api

    @property
    def apps(self):
        if self._apps is None:
            from kubernetes import client

            from src.services.k8s import api_client

            self._apps = client.AppsV1Api(api_client(get_settings().kubeconfig_chaos_injector))
        return self._apps

    # ----- đọc -----
    def status(self, user: User) -> ChaosStatus:
        with self._lock:
            external = self._sync()
            return ChaosStatus(active=self._active[0] if self._active else None,
                               cooldown_until=self._cooldown_until(user), external=external)

    def _cooldown_until(self, user: User) -> datetime | None:
        last = self._last_by_user.get(user.username)
        if last is None:
            return None
        until = last + timedelta(minutes=CHAOS_COOLDOWN_MINUTES)
        return until if until > self.clock() else None

    # ----- tiêm -----
    def inject(self, user: User, scenario_id: str) -> ChaosRun:
        profile = get_profile()
        if not profile.chaos:  # G4-20: app profile không có kịch bản chaos (vd. generic trên k3s của khách)
            self.audit(user.username, "chaos.inject", scenario_id, "blocked", {"code": "ACTION_NOT_ALLOWED"})
            raise ChaosError(403, "ACTION_NOT_ALLOWED", f"App profile {profile.name} không có kịch bản chaos")
        scenario = self._scenarios.get(scenario_id)
        if scenario is None:  # schema đã chặn (audit ở api/audited.py); giữ cho chắc khi gọi trực tiếp
            self.audit(user.username, "chaos.inject", scenario_id, "blocked", {"code": "VALIDATION_ERROR"})
            raise ChaosError(422, "VALIDATION_ERROR", f"kịch bản {scenario_id!r} không có trong danh mục")
        with self._lock:
            try:
                self._precheck(user, self._sync())
            except ChaosError as e:
                self.audit(user.username, "chaos.inject", scenario_id, "blocked", {"code": e.code})
                raise
            now = self.clock()
            run = ChaosRun(
                id="ch_" + uuid4().hex[:8], scenario=scenario.id, target=scenario.target, fault_type=scenario.fault_type,
                started_by=user.username, started_at=now, expires_at=now + timedelta(minutes=CHAOS_TTL_MINUTES),
            )
            if scenario.kind == "deploy":
                fault = DEPLOY_FAULTS[scenario.id]
                obj = (DEPLOY, fault.deployment)
            else:
                body = self._body(scenario.id, run)
                obj = (PLURALS[body["kind"]], body["metadata"]["name"])
            self._write_label(run)  # nhãn TRƯỚC khi tiêm
            try:
                if scenario.kind == "deploy":
                    self._patch_deploy(fault, self._inject_patch(fault, run))
                else:
                    self.api.create_namespaced_custom_object(GROUP, VERSION, allowed_namespace(), obj[0], body)
            except Exception as e:
                self.audit(user.username, "chaos.inject", scenario.id, "error", {"chaos_id": run.id, "error": str(e)[:200]})
                raise ChaosError(502, "CHAOS_INJECT_FAILED", f"Không tạo được sự cố: {_reason(e)}") from e
            self._active = (run, [obj])
            self._last_by_user[user.username] = now
        self.audit(user.username, "chaos.inject", scenario.id, "ok",
                   {"chaos_id": run.id, "target": run.target, "fault_type": run.fault_type})
        logger.info("chaos %s (%s) bởi %s, hết hạn %s", run.scenario, run.id, user.username, run.expires_at)
        if self.schedule_reap:
            t = threading.Timer((run.expires_at - now).total_seconds() + 1, self.reap)
            t.daemon = True
            t.start()
        return run

    def _precheck(self, user: User, external: list[str]) -> None:
        if self._active is not None:
            run = self._active[0]
            raise ChaosError(409, "CHAOS_ALREADY_RUNNING",
                             f"Đang chạy {run.scenario} (bởi {run.started_by}), tự xoá lúc {run.expires_at:%H:%M:%S} UTC")
        if external:
            raise ChaosError(409, "CHAOS_ALREADY_RUNNING",
                             f"Đang có sự cố tạo ngoài dashboard trong {allowed_namespace()}: {', '.join(external)}")
        until = self._cooldown_until(user)
        if until is not None:
            wait = int((until - self.clock()).total_seconds()) + 1
            raise ChaosError(429, "CHAOS_COOLDOWN", f"Mỗi tài khoản 1 sự cố / {CHAOS_COOLDOWN_MINUTES} phút, thử lại sau {wait}s")

    def _body(self, scenario_id: str, run: ChaosRun) -> dict:
        body = copy.deepcopy(load_manifest(scenario_id, self.manifest_dir))
        meta = body["metadata"]
        meta["name"] = f"{meta['name']}-{run.id.removeprefix('ch_')}"
        meta["labels"] = {**(meta.get("labels") or {}), LABEL_ID: run.id, LABEL_SCENARIO: scenario_id}
        # Để dựng lại sự cố (người tạo, giờ tạo, cooldown) khi backend restart.
        meta["annotations"] = {**(meta.get("annotations") or {}), ANN_STARTED_BY: run.started_by,
                               ANN_STARTED_AT: run.started_at.isoformat()}
        return body

    def _write_label(self, run: ChaosRun) -> None:
        self.labels_path.parent.mkdir(parents=True, exist_ok=True)
        with self.labels_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(run.model_dump(mode="json"), ensure_ascii=False) + "\n")

    # ----- deploy lỗi (G5-26.3) -----
    def _patch_deploy(self, fault: DeployFault, body: dict) -> None:
        self.apps.patch_namespaced_deployment(fault.deployment, allowed_namespace(), body,
                                              _content_type="application/strategic-merge-patch+json")

    @staticmethod
    def _inject_patch(fault: DeployFault, run: ChaosRun) -> dict:
        return {
            "metadata": {
                "labels": {LABEL_FAULT_ID: run.id, LABEL_FAULT_SCENARIO: run.scenario,
                           LABEL_FAULT_BY: _label_value(run.started_by),
                           LABEL_FAULT_AT: str(int(run.started_at.timestamp()))},
                "annotations": {ANN_CHANGE_ACTOR: run.started_by, ANN_CHANGE_NOTE: None},
            },
            "spec": {"template": {"spec": {"containers": [
                {"name": fault.container, "env": [{"name": k, "value": v} for k, v in fault.env.items()]}]}}},
        }

    @staticmethod
    def _revert_patch(fault: DeployFault, actor: str) -> dict:
        return {
            "metadata": {"labels": dict.fromkeys(FAULT_LABELS),
                         "annotations": {ANN_CHANGE_ACTOR: actor, ANN_CHANGE_NOTE: REVERT_NOTE}},
            "spec": {"template": {"spec": {"containers": [
                {"name": fault.container, "env": [{"name": k, "$patch": "delete"} for k in fault.env]}]}}},
        }

    def _revert_deploy(self, name: str, actor: str) -> None:
        for fault in DEPLOY_FAULTS.values():
            if fault.deployment == name:
                self._patch_deploy(fault, self._revert_patch(fault, actor))
                return

    def _scan_deploys(self) -> tuple[dict[str, list[dict]], list[str]]:
        """Deployment của kịch bản deploy lỗi: (của dashboard theo fault-id, đang mang env lỗi mà không do dashboard).
        Đồng thời gỡ annotation người thay đổi khi controller đã chép xuống ReplicaSet."""
        own: dict[str, list[dict]] = {}
        external: list[str] = []
        for name in sorted({f.deployment for f in DEPLOY_FAULTS.values()}):
            try:
                d = _as_dict(self.apps.read_namespaced_deployment(name, allowed_namespace()))
            except Exception as e:
                if getattr(e, "status", None) != 404:
                    logger.warning("không đọc được deployment %s: %s", name, e)
                continue
            meta = d.get("metadata") or {}
            labels = meta.get("labels") or {}
            fault_id = labels.get(LABEL_FAULT_ID)
            if fault_id and not _has_fault_env(d, name):
                # G5-27: env lỗi đã bị gỡ ngoài dashboard (rollout undo qua HITL, kubectl): sự cố đã hết. Chỉ gỡ label
                # (metadata, không tạo revision); `_sync` thấy run không còn → `chaos.clear_external`.
                try:
                    self.apps.patch_namespaced_deployment(
                        name, allowed_namespace(), {"metadata": {"labels": dict.fromkeys(FAULT_LABELS)}},
                        _content_type="application/strategic-merge-patch+json")
                except Exception as e:
                    logger.warning("không gỡ được label kịch bản của %s: %s", name, e)
            elif fault_id:
                own.setdefault(fault_id, []).append({**d, "_kind": "Deployment", "_plural": DEPLOY})
            elif _has_fault_env(d, name):
                external.append(f"Deployment/{name}")
            ann = meta.get("annotations") or {}
            observed = (d.get("status") or {}).get("observedGeneration") or 0
            if (ANN_CHANGE_ACTOR in ann or ANN_CHANGE_NOTE in ann) and observed >= (meta.get("generation") or 0):
                try:
                    self.apps.patch_namespaced_deployment(
                        name, allowed_namespace(),
                        {"metadata": {"annotations": {ANN_CHANGE_ACTOR: None, ANN_CHANGE_NOTE: None}}},
                        _content_type="application/strategic-merge-patch+json")
                except Exception as e:
                    logger.warning("không gỡ được annotation người thay đổi của %s: %s", name, e)
        return own, external

    # ----- đối chiếu với cluster -----
    def _scan(self) -> tuple[dict[str, list[dict]], list[str]]:
        """Object Chaos Mesh trong boutique: (của dashboard theo chaos-id, sự cố ngoài dashboard còn hiệu lực)."""
        own: dict[str, list[dict]] = {}
        external: list[str] = []
        for kind, plural in PLURALS.items():
            for o in self.api.list_namespaced_custom_object(GROUP, VERSION, allowed_namespace(), plural).get("items", []):
                o = {**o, "_kind": kind, "_plural": plural}
                meta = o.get("metadata", {})
                chaos_id = (meta.get("labels") or {}).get(LABEL_ID)
                if chaos_id:
                    own.setdefault(chaos_id, []).append(o)
                    continue
                if any(r.get("kind") == "Schedule" for r in meta.get("ownerReferences") or []):
                    continue  # con của một Schedule: đã tính theo Schedule cha
                if kind == "Schedule" or _phase(o) == "Run":
                    external.append(f"{kind}/{meta.get('name')}")
        deploy_own, deploy_external = self._scan_deploys()
        for fault_id, objs in deploy_own.items():
            own.setdefault(fault_id, []).extend(objs)
        return own, external + deploy_external

    def _sync(self) -> list[str]:
        """Đưa `_active` về đúng cluster; xoá sự cố quá 10 phút. Trả về sự cố ngoài dashboard. Gọi khi giữ lock."""
        now = self.clock()
        own, external = self._scan()
        if self._active:
            run, objs = self._active
            if run.expires_at <= now:
                self._delete(objs, actor="system")
                self._active = None
                own.pop(run.id, None)
                self.audit("system", "chaos.expire", run.scenario, "ok", {"chaos_id": run.id})
            elif run.id not in own:  # bị xoá ngoài dashboard (make chaos-clear, kubectl delete)
                self._active = None
                self.audit("system", "chaos.clear_external", run.scenario, "ok", {"chaos_id": run.id})
                logger.info("chaos %s (%s) đã bị xoá ngoài dashboard", run.scenario, run.id)
        orphans: list[tuple[str, str]] = []
        for chaos_id, objs in own.items():
            if self._active and self._active[0].id == chaos_id:
                continue
            run = self._rebuild(chaos_id, objs)
            if run is None or run.expires_at <= now:
                orphans.extend((o["_plural"], o["metadata"]["name"]) for o in objs)
            elif self._active is None or run.started_at > self._active[0].started_at:
                # backend restart: nhận lại sự cố còn hạn (nếu có nhiều — chỉ xảy ra khi lỗi — giữ cái mới nhất)
                if self._active:
                    orphans.extend(self._active[1])
                self._active = (run, [(o["_plural"], o["metadata"]["name"]) for o in objs])
                last = self._last_by_user.get(run.started_by)
                if last is None or last < run.started_at:
                    self._last_by_user[run.started_by] = run.started_at
                logger.info("nhận lại chaos %s (%s) từ cluster", run.scenario, run.id)
            else:
                orphans.extend((o["_plural"], o["metadata"]["name"]) for o in objs)
        self._delete(orphans, actor="system")
        if self._active:
            run, _ = self._active
            objs = own.get(run.id, [])
            finished = bool(objs) and all(o["_kind"] not in ("Schedule", "Deployment") and _phase(o) == "Stop"
                                          for o in objs)
            run.status = "finished" if finished else "running"
        return external

    def _rebuild(self, chaos_id: str, objs: list[dict]) -> ChaosRun | None:
        meta = objs[0].get("metadata", {})
        if objs[0].get("_plural") == DEPLOY:
            labels = meta.get("labels") or {}
            scenario = self._scenarios.get(labels.get(LABEL_FAULT_SCENARIO, ""))
            try:
                started_at = datetime.fromtimestamp(int(labels.get(LABEL_FAULT_AT, "")), UTC)
            except ValueError:
                return None
            if scenario is None:
                return None
            return ChaosRun(id=chaos_id, scenario=scenario.id, target=scenario.target, fault_type=scenario.fault_type,
                            started_by=labels.get(LABEL_FAULT_BY, "?"), started_at=started_at,
                            expires_at=started_at + timedelta(minutes=CHAOS_TTL_MINUTES))
        scenario = self._scenarios.get((meta.get("labels") or {}).get(LABEL_SCENARIO, ""))
        ann = meta.get("annotations") or {}
        started_at = _parse_ts(ann.get(ANN_STARTED_AT)) or _parse_ts(meta.get("creationTimestamp"))
        if scenario is None or started_at is None:
            return None
        return ChaosRun(id=chaos_id, scenario=scenario.id, target=scenario.target, fault_type=scenario.fault_type,
                        started_by=ann.get(ANN_STARTED_BY, "?"), started_at=started_at,
                        expires_at=started_at + timedelta(minutes=CHAOS_TTL_MINUTES))

    # ----- dọn -----
    def reap(self) -> None:
        """Xoá sự cố của dashboard đã quá 10 phút (kể cả object còn sót sau khi backend restart)."""
        with self._lock:
            self._sync()

    def reset(self, user: User) -> ChaosStatus:
        if user.role != "lead":
            self.audit(user.username, "chaos.reset", None, "blocked", {"code": "ROLE_FORBIDDEN"})
            raise ChaosError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được reset môi trường")
        with self._lock:
            deleted = []
            for plural in PLURALS.values():
                for o in self.api.list_namespaced_custom_object(GROUP, VERSION, allowed_namespace(), plural).get("items", []):
                    deleted.append((plural, o["metadata"]["name"]))
            own, external = self._scan_deploys()  # gồm cả env lỗi đặt ngoài dashboard
            names = {o["metadata"]["name"] for objs in own.values() for o in objs}
            names |= {x.split("/", 1)[1] for x in external}
            deleted.extend((DEPLOY, n) for n in sorted(names))
            self._delete(deleted, actor=user.username)
            self._active = None
        self.audit(user.username, "chaos.reset", None, "ok", {"deleted": [f"{p}/{n}" for p, n in deleted]})
        return self.status(user)

    def _delete(self, objs: list[tuple[str, str]], *, actor: str) -> None:
        """Xoá object Chaos Mesh; với kịch bản deploy lỗi: hoàn tác (bỏ env, ghi `actor` cho revision hoàn tác)."""
        for plural, name in objs:
            try:
                if plural == DEPLOY:
                    self._revert_deploy(name, actor)
                    continue
                self.api.delete_namespaced_custom_object(GROUP, VERSION, allowed_namespace(), plural, name)
            except Exception as e:
                if getattr(e, "status", None) != 404:
                    logger.warning("không xoá được %s/%s: %s", plural, name, e)


def _as_dict(obj) -> dict:
    """Deployment của kubernetes client (model) hoặc dict của API giả → dict khoá camelCase như JSON của API."""
    if isinstance(obj, dict):
        return obj
    from kubernetes import client

    return client.ApiClient().sanitize_for_serialization(obj)


def _has_fault_env(d: dict, name: str) -> bool:
    names = {k for f in DEPLOY_FAULTS.values() if f.deployment == name for k in f.env}
    for c in (((d.get("spec") or {}).get("template") or {}).get("spec") or {}).get("containers") or []:
        if any(e.get("name") in names for e in c.get("env") or []):
            return True
    return False


def _label_value(s: str) -> str:
    """Giá trị label hợp lệ (≤ 63, chữ / số / - _ ., đầu cuối là chữ số)."""
    v = re.sub(r"[^A-Za-z0-9_.-]", "-", s)[:63].strip("-_.")
    return v or "unknown"


def _phase(o: dict) -> str | None:
    """desiredPhase của Chaos Mesh: Run khi đang tiêm, Stop khi hết duration / pause / one-shot đã xong."""
    return ((o.get("status") or {}).get("experiment") or {}).get("desiredPhase")


def _parse_ts(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _reason(e: Exception) -> str:
    status = getattr(e, "status", None)
    if status == 403:
        return "API server từ chối (RBAC của chaos-injector)"
    return f"{status or ''} {getattr(e, 'reason', '') or type(e).__name__}".strip()


@lru_cache
def get_chaos_service() -> ChaosService:
    mode = get_settings().chaos_mode
    logger.info("chaos mode: %s", mode)
    return ChaosService() if mode == "k8s" else ChaosService(InMemoryChaosApi())
