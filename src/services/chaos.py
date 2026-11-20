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

`CHAOS_MODE=fake` (mặc định) dùng `InMemoryChaosApi`: không chạm cluster, cho dev dashboard và test.
Chỉ môi trường deploy đặt `CHAOS_MODE=k8s` (kubeconfig_chaos_injector).
"""

from __future__ import annotations

import copy
import json
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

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
from src.models.proposal import ALLOWED_NAMESPACE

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
MANIFEST_DIR = Path(__file__).resolve().parents[2] / "infra" / "manifests" / "chaos-examples"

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
    if not namespaces or any(ns != ALLOWED_NAMESPACE for ns in namespaces):
        raise ValueError(f"{path.name}: chỉ được nhắm namespace {ALLOWED_NAMESPACE}, thấy {sorted(set(namespaces))}")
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


# ---------------- service ----------------
class ChaosService:
    def __init__(
        self,
        api=None,
        *,
        manifest_dir: Path = MANIFEST_DIR,
        labels_path: str | Path | None = None,
        audit: AuditFn | None = None,
        clock: Callable[[], datetime] = utcnow,
        schedule_reap: bool = True,
    ):
        self._api = api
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

    # ----- đọc -----
    def status(self, user: User) -> ChaosStatus:
        self.reap()
        with self._lock:
            return ChaosStatus(active=self._active[0] if self._active else None, cooldown_until=self._cooldown_until(user))

    def _cooldown_until(self, user: User) -> datetime | None:
        last = self._last_by_user.get(user.username)
        if last is None:
            return None
        until = last + timedelta(minutes=CHAOS_COOLDOWN_MINUTES)
        return until if until > self.clock() else None

    # ----- tiêm -----
    def inject(self, user: User, scenario_id: str) -> ChaosRun:
        self.reap()
        scenario = self._scenarios.get(scenario_id)
        if scenario is None:  # schema đã chặn (audit ở api/audited.py); giữ cho chắc khi gọi trực tiếp
            self.audit(user.username, "chaos.inject", scenario_id, "blocked", {"code": "VALIDATION_ERROR"})
            raise ChaosError(422, "VALIDATION_ERROR", f"kịch bản {scenario_id!r} không có trong danh mục")
        with self._lock:
            try:
                self._precheck(user)
            except ChaosError as e:
                self.audit(user.username, "chaos.inject", scenario_id, "blocked", {"code": e.code})
                raise
            now = self.clock()
            run = ChaosRun(
                id="ch_" + uuid4().hex[:8], scenario=scenario.id, target=scenario.target, fault_type=scenario.fault_type,
                started_by=user.username, started_at=now, expires_at=now + timedelta(minutes=CHAOS_TTL_MINUTES),
            )
            body = self._body(scenario.id, run.id)
            plural = PLURALS[body["kind"]]
            self._write_label(run)  # nhãn TRƯỚC khi tiêm
            try:
                self.api.create_namespaced_custom_object(GROUP, VERSION, ALLOWED_NAMESPACE, plural, body)
            except Exception as e:
                self.audit(user.username, "chaos.inject", scenario.id, "error", {"chaos_id": run.id, "error": str(e)[:200]})
                raise ChaosError(502, "CHAOS_INJECT_FAILED", f"Không tạo được sự cố: {_reason(e)}") from e
            self._active = (run, [(plural, body["metadata"]["name"])])
            self._last_by_user[user.username] = now
        self.audit(user.username, "chaos.inject", scenario.id, "ok",
                   {"chaos_id": run.id, "target": run.target, "fault_type": run.fault_type})
        logger.info("chaos %s (%s) bởi %s, hết hạn %s", run.scenario, run.id, user.username, run.expires_at)
        if self.schedule_reap:
            t = threading.Timer((run.expires_at - now).total_seconds() + 1, self.reap)
            t.daemon = True
            t.start()
        return run

    def _precheck(self, user: User) -> None:
        if self._active is not None:
            run = self._active[0]
            raise ChaosError(409, "CHAOS_ALREADY_RUNNING",
                             f"Đang chạy {run.scenario} (bởi {run.started_by}), tự xoá lúc {run.expires_at:%H:%M:%S} UTC")
        foreign = self._foreign_active()
        if foreign:
            raise ChaosError(409, "CHAOS_ALREADY_RUNNING", f"Đang có sự cố khác trong {ALLOWED_NAMESPACE}: {', '.join(foreign)}")
        until = self._cooldown_until(user)
        if until is not None:
            wait = int((until - self.clock()).total_seconds()) + 1
            raise ChaosError(429, "CHAOS_COOLDOWN", f"Mỗi tài khoản 1 sự cố / {CHAOS_COOLDOWN_MINUTES} phút, thử lại sau {wait}s")

    def _body(self, scenario_id: str, chaos_id: str) -> dict:
        body = copy.deepcopy(load_manifest(scenario_id, self.manifest_dir))
        meta = body["metadata"]
        meta["name"] = f"{meta['name']}-{chaos_id.removeprefix('ch_')}"
        meta["labels"] = {**(meta.get("labels") or {}), LABEL_ID: chaos_id, LABEL_SCENARIO: scenario_id}
        return body

    def _write_label(self, run: ChaosRun) -> None:
        self.labels_path.parent.mkdir(parents=True, exist_ok=True)
        with self.labels_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(run.model_dump(mode="json"), ensure_ascii=False) + "\n")

    def _foreign_active(self) -> list[str]:
        """Object Chaos Mesh trong boutique không do dashboard tạo mà còn hiệu lực."""
        out = []
        for kind, plural in PLURALS.items():
            for o in self.api.list_namespaced_custom_object(GROUP, VERSION, ALLOWED_NAMESPACE, plural).get("items", []):
                meta = o.get("metadata", {})
                if LABEL_ID in (meta.get("labels") or {}):
                    continue
                if any(r.get("kind") == "Schedule" for r in meta.get("ownerReferences") or []):
                    continue  # con của một Schedule: đã tính theo Schedule cha
                phase = ((o.get("status") or {}).get("experiment") or {}).get("desiredPhase")
                if kind == "Schedule" or phase == "Run":
                    out.append(f"{kind}/{meta.get('name')}")
        return out

    # ----- dọn -----
    def reap(self) -> None:
        """Xoá sự cố của dashboard đã quá 10 phút (kể cả object còn sót sau khi backend restart)."""
        now = self.clock()
        with self._lock:
            if self._active and self._active[0].expires_at <= now:
                run, objs = self._active
                self._delete(objs)
                self._active = None
                self.audit("system", "chaos.expire", run.scenario, "ok", {"chaos_id": run.id})
            orphans = []
            for plural in PLURALS.values():
                for o in self.api.list_namespaced_custom_object(GROUP, VERSION, ALLOWED_NAMESPACE, plural,
                                                                label_selector=LABEL_ID).get("items", []):
                    created = _parse_ts(o["metadata"].get("creationTimestamp"))
                    is_active = self._active and (plural, o["metadata"]["name"]) in self._active[1]
                    if not is_active and created and created + timedelta(minutes=CHAOS_TTL_MINUTES) <= now:
                        orphans.append((plural, o["metadata"]["name"]))
            self._delete(orphans)

    def reset(self, user: User) -> ChaosStatus:
        if user.role != "lead":
            self.audit(user.username, "chaos.reset", None, "blocked", {"code": "ROLE_FORBIDDEN"})
            raise ChaosError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được reset môi trường")
        with self._lock:
            deleted = []
            for plural in PLURALS.values():
                for o in self.api.list_namespaced_custom_object(GROUP, VERSION, ALLOWED_NAMESPACE, plural).get("items", []):
                    deleted.append((plural, o["metadata"]["name"]))
            self._delete(deleted)
            self._active = None
        self.audit(user.username, "chaos.reset", None, "ok", {"deleted": [f"{p}/{n}" for p, n in deleted]})
        return self.status(user)

    def _delete(self, objs: list[tuple[str, str]]) -> None:
        for plural, name in objs:
            try:
                self.api.delete_namespaced_custom_object(GROUP, VERSION, ALLOWED_NAMESPACE, plural, name)
            except Exception as e:
                if getattr(e, "status", None) != 404:
                    logger.warning("không xoá được %s/%s: %s", plural, name, e)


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
