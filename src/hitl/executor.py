"""Thực thi hành động đã duyệt bằng SA remediation-executor, chỉ trong namespace boutique (MVP-07).

Đây là file DUY NHẤT được dựng client từ kubeconfig của danh tính ghi (luật 3,
tests/test_sa_isolation.py). Quyết định *có được chạy hay không* (RBAC người dùng, SoD, hết hạn
15 phút) thuộc `policy.py` / `proposals.py` (MVP-06); executor chỉ kiểm lại allowlist + namespace
như một lớp phòng thủ nữa, rồi dry-run và chạy.

Cách dùng (MVP-06):

    ex = get_executor()
    proposal.dry_run = ex.dry_run(proposal)            # lúc tạo proposal và lúc approve (recheck)
    result = ex.execute(proposal)                      # CHẶN tới 3 phút: gọi trong thread / background task
    → proposal.status = result.status                  # executed | rolled_back | escalated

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
from src.models.proposal import ALLOWED_NAMESPACE, SCALE_MAX, SCALE_MIN, DryRunResult, Proposal

logger = logging.getLogger("itops.hitl.executor")

ExecutionStatus = Literal["executed", "rolled_back", "escalated"]
ALLOWED_ACTIONS = frozenset({"rollout_restart", "scale"})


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
    def dry_run(self, proposal: Proposal) -> DryRunResult: ...

    def execute(self, proposal: Proposal) -> ExecutionResult: ...


def guard(proposal: Proposal) -> None:
    """Allowlist kiểm lại ở tầng thực thi (policy đã kiểm trước, đây là lớp thứ hai)."""
    if proposal.namespace != ALLOWED_NAMESPACE:
        raise ActionNotAllowedError(f"chỉ được thao tác trong namespace {ALLOWED_NAMESPACE}")
    if proposal.action not in ALLOWED_ACTIONS:
        raise ActionNotAllowedError(f"hành động {proposal.action!r} ngoài allowlist")
    if proposal.action == "scale" and not (proposal.replicas and SCALE_MIN <= proposal.replicas <= SCALE_MAX):
        raise ActionNotAllowedError(f"scale cần replicas trong [{SCALE_MIN}, {SCALE_MAX}]")


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------- Kubernetes ----------------
class K8sExecutor:
    """Chạy thật qua AppsV1Api. `apps`, `sleep`, `clock` inject được để test không cần cluster."""

    def __init__(
        self,
        apps=None,
        *,
        rollout_timeout_s: float | None = None,
        poll_s: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._apps = apps
        self.namespace = ALLOWED_NAMESPACE
        self.rollout_timeout_s = rollout_timeout_s or get_settings().executor_rollout_timeout_seconds
        self.poll_s = poll_s
        self._sleep = sleep
        self._clock = clock

    @property
    def apps(self):
        if self._apps is None:
            from kubernetes import client

            from src.services.k8s import api_client

            # Không bao giờ rơi về token trong cluster của pod (rca-reader): thiếu kubeconfig là lỗi.
            self._apps = client.AppsV1Api(api_client(get_settings().kubeconfig_remediation_executor))
        return self._apps

    # ----- dry-run -----
    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        try:
            self._apply(proposal, dry_run=True)
        except Exception as e:  # ApiException 403/404/422, mạng...
            return DryRunResult(ok=False, output=_api_error(e, proposal))
        verb = "restarted" if proposal.action == "rollout_restart" else f"scaled to {proposal.replicas}"
        return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} {verb} (server dry run)")

    # ----- thực thi -----
    def execute(self, proposal: Proposal) -> ExecutionResult:
        guard(proposal)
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


def _api_error(e: Exception, proposal: Proposal) -> str:
    status = getattr(e, "status", None)
    if status == 404:
        return f"deployment {proposal.target} không tồn tại trong {ALLOWED_NAMESPACE}"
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

    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        self.calls.append(("dry_run", proposal.action, proposal.target))
        if proposal.target in self.missing:
            return DryRunResult(ok=False, output=f"deployment {proposal.target} không tồn tại trong {ALLOWED_NAMESPACE}")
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
