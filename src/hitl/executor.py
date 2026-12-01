"""Thực thi hành động đã duyệt bằng SA remediation-executor, chỉ trong namespace của app (MVP-07, G4-20).

Đây là file DUY NHẤT được dựng client từ kubeconfig của danh tính ghi (luật 3,
tests/test_sa_isolation.py). Quyết định *có được chạy hay không* (RBAC người dùng, SoD, hết hạn
15 phút) thuộc `policy.py` / `proposals.py` (MVP-06); executor chỉ kiểm lại allowlist + namespace
như một lớp phòng thủ nữa, rồi dry-run và chạy.

Cách dùng (MVP-06):

    ex = get_executor()
    proposal.pod = proposal.pod or ex.select_pod(target)  # delete_pod: chốt pod lúc tạo, người duyệt thấy tên
    proposal.dry_run = ex.dry_run(proposal)            # lúc tạo proposal và lúc approve (recheck)
    result = ex.execute(proposal)                      # CHẶN tới 3 phút: gọi trong thread / background task
    → proposal.status = result.status                  # executed | rolled_back | escalated

`delete_pod` (G4-16, PRD F12.2): đúng 1 pod, chọn lúc tạo đề xuất; trước khi xoá kiểm pod thuộc đúng Deployment qua
`ownerReferences` (pod → ReplicaSet → Deployment), xoá với precondition UID, rồi chờ pod thay thế Ready. Không có
rollback (ReplicaSet tự tạo pod mới); pod mới không Ready trong hạn → `escalated`.

`EXECUTOR_MODE=fake` (mặc định) dùng `FakeExecutor`: không chạm cluster, để dev/test MVP-06 và dashboard.
Chỉ môi trường deploy đặt `EXECUTOR_MODE=k8s`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Literal, Protocol

from src.config import get_settings
from src.hitl.dry_run import restart_patch, scale_patch
from src.models.proposal import (
    ALLOWED_ACTIONS,
    SCALE_MAX,
    SCALE_MIN,
    DryRunResult,
    Proposal,
    allowed_namespace,
    protected_reason,
)

logger = logging.getLogger("itops.hitl.executor")

ExecutionStatus = Literal["executed", "rolled_back", "escalated"]


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionStatus
    output: str  # mô tả cho người đọc, lưu vào Proposal.execution_output
    previous_replicas: int | None = None  # scale: số replica trước khi chạy (để audit / rollback)
    error: str | None = None
    finished_at: datetime | None = None


class ActionNotAllowedError(ValueError):
    """Hành động ngoài allowlist / ngoài namespace. Route map sang 403 ACTION_NOT_ALLOWED."""


class Executor(Protocol):
    def select_pod(self, target: str) -> str | None:
        """delete_pod: pod nên xoá của Deployment `target` (chưa Ready → nhiều restart → cũ nhất); None nếu không có."""
        ...

    def dry_run(self, proposal: Proposal) -> DryRunResult: ...

    def execute(self, proposal: Proposal) -> ExecutionResult: ...


def guard(proposal: Proposal) -> None:
    """Allowlist kiểm lại ở tầng thực thi (policy đã kiểm trước, đây là lớp thứ hai)."""
    allowed = allowed_namespace()
    if proposal.namespace != allowed:
        raise ActionNotAllowedError(f"chỉ được thao tác trong namespace {allowed}")
    if proposal.action not in ALLOWED_ACTIONS:
        raise ActionNotAllowedError(f"hành động {proposal.action!r} ngoài allowlist")
    reason = protected_reason(proposal.action, proposal.target)
    if reason:
        raise ActionNotAllowedError(reason)
    if proposal.action == "scale" and not (proposal.replicas and SCALE_MIN <= proposal.replicas <= SCALE_MAX):
        raise ActionNotAllowedError(f"scale cần replicas trong [{SCALE_MIN}, {SCALE_MAX}]")
    if proposal.pod is not None and proposal.action != "delete_pod":
        raise ActionNotAllowedError(f"{proposal.action} không nhận pod")
    if proposal.action == "delete_pod" and not proposal.pod:
        raise ActionNotAllowedError("delete_pod cần đúng 1 pod")


class PodNotOwnedError(LookupError):
    """Pod không còn / không thuộc Deployment target: dry-run lỗi, không xoá gì."""


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------- Kubernetes ----------------
class K8sExecutor:
    """Chạy thật qua AppsV1Api. `apps`, `sleep`, `clock` inject được để test không cần cluster."""

    def __init__(
        self,
        apps=None,
        core=None,
        *,
        rollout_timeout_s: float | None = None,
        poll_s: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._apps = apps
        self._core = core
        self._api = None  # một ApiClient (kubeconfig remediation-executor) dùng chung cho apps + core
        self.namespace = allowed_namespace()
        self.rollout_timeout_s = rollout_timeout_s or get_settings().executor_rollout_timeout_seconds
        self.poll_s = poll_s
        self._sleep = sleep
        self._clock = clock

    def _api_client(self):
        if self._api is None:
            from src.services.k8s import api_client

            # Không bao giờ rơi về token trong cluster của pod (rca-reader): thiếu kubeconfig là lỗi.
            self._api = api_client(get_settings().kubeconfig_remediation_executor)
        return self._api

    @property
    def apps(self):
        if self._apps is None:
            from kubernetes import client

            self._apps = client.AppsV1Api(self._api_client())
        return self._apps

    @property
    def core(self):
        if self._core is None:
            from kubernetes import client

            self._core = client.CoreV1Api(self._api_client())
        return self._core

    # ----- delete_pod: chọn pod -----
    def select_pod(self, target: str) -> str | None:
        try:
            pods = [p for p in self._deployment_pods(target) if not p.metadata.deletion_timestamp]
        except Exception as e:
            logger.warning("Không liệt kê được pod của %s: %s", target, e)
            return None
        if not pods:
            return None
        pods.sort(key=lambda p: (_is_ready(p), -_restarts(p), p.metadata.creation_timestamp or _now()))
        return pods[0].metadata.name

    # ----- dry-run -----
    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        try:
            if proposal.action == "delete_pod":
                pod = self._owned_pod(proposal)
                self._delete_pod(pod, dry_run=True)
                return DryRunResult(ok=True, output=f'pod "{proposal.pod}" deleted (server dry run)')
            self._apply(proposal, dry_run=True)
        except Exception as e:  # ApiException 403/404/422, mạng, pod không thuộc target...
            return DryRunResult(ok=False, output=_api_error(e, proposal))
        verb = "restarted" if proposal.action == "rollout_restart" else f"scaled to {proposal.replicas}"
        return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} {verb} (server dry run)")

    # ----- thực thi -----
    def execute(self, proposal: Proposal) -> ExecutionResult:
        guard(proposal)
        if proposal.action == "delete_pod":
            return self._execute_delete_pod(proposal)
        previous = None
        try:
            if proposal.action == "scale":
                previous = self._current_replicas(proposal.target)
            self._apply(proposal, dry_run=True)  # recheck ngay trước khi chạy (TOCTOU)
            self._apply(proposal, dry_run=False)
        except Exception as e:
            # Chưa đổi gì (lỗi trước / tại lần patch thật) → không cần hoàn tác, chuyển người xử lý.
            return ExecutionResult("escalated", f"Không thực thi được: {_api_error(e, proposal)}", previous,
                                   error=str(e)[:500], finished_at=_now())

        ok, detail = self._wait_rollout(proposal.target)
        if ok:
            what = "restart" if proposal.action == "rollout_restart" else f"scale {previous} → {proposal.replicas}"
            return ExecutionResult("executed", f"{what} {proposal.target}: {detail}", previous, finished_at=_now())

        logger.warning("rollout %s lỗi: %s", proposal.target, detail)
        if proposal.action == "scale" and previous is not None:
            return self._rollback_scale(proposal, previous, detail)
        return ExecutionResult("escalated", f"Rollout {proposal.target} không hoàn tất: {detail}. Cần người xử lý.",
                               previous, error=detail, finished_at=_now())

    def _execute_delete_pod(self, proposal: Proposal) -> ExecutionResult:
        """Xoá đúng 1 pod đã duyệt. Không có rollback: ReplicaSet tạo pod mới; pod mới không Ready kịp → escalate."""
        try:
            pod = self._owned_pod(proposal)  # kiểm lại owner ngay trước khi chạy (TOCTOU)
            self._delete_pod(pod, dry_run=True)
            self._delete_pod(pod, dry_run=False)
        except Exception as e:
            return ExecutionResult("escalated", f"Không thực thi được: {_api_error(e, proposal)}",
                                   error=str(e)[:500], finished_at=_now())
        ok, detail = self._wait_replaced(proposal.target, pod.metadata.uid)
        if ok:
            return ExecutionResult("executed", f"delete pod {proposal.pod}: {detail}", finished_at=_now())
        logger.warning("pod thay thế của %s lỗi: %s", proposal.target, detail)
        return ExecutionResult("escalated", f"Đã xoá pod {proposal.pod} nhưng pod thay thế chưa sẵn sàng: {detail}. "
                               "Cần người xử lý.", error=detail, finished_at=_now())

    def _rollback_scale(self, proposal: Proposal, previous: int, cause: str) -> ExecutionResult:
        try:
            self.apps.patch_namespaced_deployment_scale(proposal.target, self.namespace, {"spec": {"replicas": previous}})
            ok, detail = self._wait_rollout(proposal.target)
        except Exception as e:
            ok, detail = False, _api_error(e, proposal)
        if ok:
            return ExecutionResult("rolled_back", f"Scale {proposal.target} lỗi ({cause}); đã hoàn tác về {previous} replica.",
                                   previous, error=cause, finished_at=_now())
        return ExecutionResult("escalated", f"Scale lỗi ({cause}) và hoàn tác về {previous} cũng lỗi ({detail}). Cần người xử lý.",
                               previous, error=f"{cause}; rollback: {detail}", finished_at=_now())

    # ----- k8s helpers -----
    def _apply(self, proposal: Proposal, *, dry_run: bool) -> None:
        kw = {"dry_run": "All"} if dry_run else {}
        if proposal.action == "rollout_restart":
            self.apps.patch_namespaced_deployment(proposal.target, self.namespace, restart_patch(_now()), **kw)
        else:
            self.apps.patch_namespaced_deployment_scale(proposal.target, self.namespace, scale_patch(proposal.replicas), **kw)

    def _deployment_pods(self, target: str) -> list:
        """Pod do Deployment `target` sở hữu (pod → ReplicaSet → Deployment), không tin vào label hay tiền tố tên."""
        dep = self.apps.read_namespaced_deployment(target, self.namespace)
        labels = (dep.spec.selector.match_labels or {}) if dep.spec.selector else {}
        if not labels:
            return []
        selector = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        rs_names = {
            rs.metadata.name
            for rs in self.apps.list_namespaced_replica_set(self.namespace, label_selector=selector).items
            if _controller(rs.metadata, "Deployment") == target
        }
        pods = self.core.list_namespaced_pod(self.namespace, label_selector=selector).items
        return [p for p in pods if _controller(p.metadata, "ReplicaSet") in rs_names]

    def _owned_pod(self, proposal: Proposal):
        for pod in self._deployment_pods(proposal.target):
            if pod.metadata.name == proposal.pod:
                return pod
        raise PodNotOwnedError(f"pod {proposal.pod} không còn hoặc không thuộc deployment {proposal.target}")

    def _delete_pod(self, pod, *, dry_run: bool) -> None:
        from kubernetes import client

        # Precondition UID: chỉ xoá đúng pod đã kiểm owner, không xoá nhầm pod khác trùng tên.
        body = client.V1DeleteOptions(preconditions=client.V1Preconditions(uid=pod.metadata.uid))
        kw = {"dry_run": "All"} if dry_run else {}
        self.core.delete_namespaced_pod(pod.metadata.name, self.namespace, body=body, **kw)

    def _wait_replaced(self, target: str, old_uid: str) -> tuple[bool, str]:
        """Chờ đủ `spec.replicas` pod Ready, không tính pod vừa xoá và pod đang dừng."""
        deadline = self._clock() + self.rollout_timeout_s
        while True:
            want = self._current_replicas(target)
            ready = [
                p for p in self._deployment_pods(target)
                if p.metadata.uid != old_uid and not p.metadata.deletion_timestamp and _is_ready(p)
            ]
            detail = f"{len(ready)}/{want} pod Ready"
            if len(ready) >= want:
                return True, f"pod thay thế đã Ready, {detail}"
            if self._clock() >= deadline:
                return False, f"quá {self.rollout_timeout_s:.0f}s: {detail}"
            self._sleep(self.poll_s)

    def _current_replicas(self, name: str) -> int:
        return int(self.apps.read_namespaced_deployment_scale(name, self.namespace).spec.replicas or 0)

    def _wait_rollout(self, name: str) -> tuple[bool, str]:
        """Như `kubectl rollout status`: chờ generation mới được quan sát và mọi replica cập nhật + available."""
        deadline = self._clock() + self.rollout_timeout_s
        detail = "chưa có trạng thái"
        while True:
            dep = self.apps.read_namespaced_deployment(name, self.namespace)
            done, detail, failed = rollout_state(dep)
            if done:
                return True, detail
            if failed:
                return False, detail
            if self._clock() >= deadline:
                return False, f"quá {self.rollout_timeout_s:.0f}s: {detail}"
            self._sleep(self.poll_s)


def rollout_state(dep) -> tuple[bool, str, bool]:
    """(xong, mô tả, thất bại hẳn) từ một V1Deployment."""
    spec_replicas = dep.spec.replicas if dep.spec.replicas is not None else 1
    st = dep.status
    for c in st.conditions or []:
        if c.type == "Progressing" and c.reason == "ProgressDeadlineExceeded":
            return False, f"ProgressDeadlineExceeded: {c.message or ''}".strip(), True
    if (st.observed_generation or 0) < (dep.metadata.generation or 0):
        return False, "chờ controller nhận spec mới", False
    updated, total, available = st.updated_replicas or 0, st.replicas or 0, st.available_replicas or 0
    if updated < spec_replicas:
        return False, f"{updated}/{spec_replicas} replica đã cập nhật", False
    if total > updated:
        return False, f"còn {total - updated} replica cũ đang dừng", False
    if available < updated:
        return False, f"{available}/{updated} replica available", False
    return True, f"rollout xong, {available}/{spec_replicas} replica available", False


def _controller(meta, kind: str) -> str | None:
    """Tên owner kiểu `kind` có controller=true, None nếu không có."""
    for ref in meta.owner_references or []:
        if ref.kind == kind and ref.controller:
            return ref.name
    return None


def _is_ready(pod) -> bool:
    return any(c.type == "Ready" and c.status == "True" for c in (pod.status.conditions or []))


def _restarts(pod) -> int:
    return sum(c.restart_count or 0 for c in (pod.status.container_statuses or []))


def _api_error(e: Exception, proposal: Proposal) -> str:
    if isinstance(e, PodNotOwnedError):
        return str(e)
    status = getattr(e, "status", None)
    if status == 404:
        if proposal.action == "delete_pod":
            return f"pod {proposal.pod} hoặc deployment {proposal.target} không tồn tại trong {proposal.namespace}"
        return f"deployment {proposal.target} không tồn tại trong {proposal.namespace}"
    if status == 409 and proposal.action == "delete_pod":
        return f"pod {proposal.pod} đã bị thay bằng pod khác (UID đổi), không xoá"
    if status == 403:
        return "API server từ chối (RBAC của remediation-executor)"
    reason = getattr(e, "reason", None) or type(e).__name__
    return f"{status or ''} {reason}: {str(getattr(e, 'body', '') or e)[:200]}".strip()


# ---------------- Fake (dev / test MVP-06 / dashboard) ----------------
class FakeExecutor:
    """Không chạm cluster. Mỗi deployment bắt đầu với 1 replica; `fail` ép kết quả để test nhánh lỗi."""

    def __init__(self, *, fail: ExecutionStatus | None = None, missing: set[str] | None = None):
        self.fail = fail
        self.missing = missing or set()
        self.replicas: dict[str, int] = {}
        self.calls: list[tuple[str, str, str]] = []  # (dry_run|execute, action, target)

    def select_pod(self, target: str) -> str | None:
        return None if target in self.missing else f"{target}-fake-0"

    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        self.calls.append(("dry_run", proposal.action, proposal.target))
        if proposal.target in self.missing:
            return DryRunResult(ok=False, output=f"deployment {proposal.target} không tồn tại trong {proposal.namespace}")
        if proposal.action == "delete_pod":
            if proposal.pod != self.select_pod(proposal.target):
                return DryRunResult(ok=False, output=f"pod {proposal.pod} không thuộc deployment {proposal.target}")
            return DryRunResult(ok=True, output=f'pod "{proposal.pod}" deleted (fake dry run)')
        verb = "restarted" if proposal.action == "rollout_restart" else f"scaled to {proposal.replicas}"
        return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} {verb} (fake dry run)")

    def execute(self, proposal: Proposal) -> ExecutionResult:
        guard(proposal)
        self.calls.append(("execute", proposal.action, proposal.target))
        previous = self.replicas.get(proposal.target, 1) if proposal.action == "scale" else None
        if proposal.target in self.missing:
            return ExecutionResult("escalated", f"deployment {proposal.target} không tồn tại", previous,
                                   error="not found", finished_at=_now())
        if self.fail:
            return ExecutionResult(self.fail, f"(fake) giả lập {self.fail}", previous, error="fake failure", finished_at=_now())
        if proposal.action == "scale":
            self.replicas[proposal.target] = proposal.replicas
        return ExecutionResult("executed", f"(fake) {proposal.action} {proposal.target} xong", previous, finished_at=_now())


@lru_cache
def get_executor() -> Executor:
    mode = get_settings().executor_mode
    logger.info("executor mode: %s", mode)
    return K8sExecutor() if mode == "k8s" else FakeExecutor()
