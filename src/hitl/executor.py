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

`rollout_undo` (G5-27, PRD E.4): quay về đúng revision ngay trước. `undo_plan` chốt (from_revision, revision, diff)
lúc tạo đề xuất; dry-run / thực thi đọc lại ReplicaSet đích (owner = Deployment target), lấy pod template của nó và
gửi JSON patch có op `test` revision hiện tại == from_revision (nguyên tử phía API server) + `replace /spec/template`.
Rollout lỗi → áp lại template trước undo (`rolled_back`); áp lại cũng lỗi → `escalated`.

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
from src.hitl.blast_radius import DeploymentInfo, LastRollout, Probe, resolve_int_or_percent
from src.hitl.dry_run import restart_patch, scale_patch, undo_patch, undo_template
from src.models.proposal import (
    ALLOWED_ACTIONS,
    SCALE_MAX,
    SCALE_MIN,
    DryRunResult,
    Proposal,
    allowed_namespace,
    protected_reason,
    undo_pinned,
)
from src.services.change_log import REVISION_HISTORY, revision_of, template_diff

logger = logging.getLogger("itops.hitl.executor")

ExecutionStatus = Literal["executed", "rolled_back", "escalated"]


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionStatus
    output: str  # mô tả cho người đọc, lưu vào Proposal.execution_output
    previous_replicas: int | None = None  # scale: số replica trước khi chạy (để audit / rollback)
    error: str | None = None
    finished_at: datetime | None = None


@dataclass(frozen=True)
class UndoPlan:
    """rollout_undo đã chốt: Deployment đang ở `from_revision`, quay về `revision`; `diff` chỉ tên env (không giá trị)."""

    from_revision: int
    revision: int
    diff: str


JSON_PATCH = "application/json-patch+json"


class ActionNotAllowedError(ValueError):
    """Hành động ngoài allowlist / ngoài namespace. Route map sang 403 ACTION_NOT_ALLOWED."""


class Executor(Protocol):
    def select_pod(self, target: str) -> str | None:
        """delete_pod: pod nên xoá của Deployment `target` (chưa Ready → nhiều restart → cũ nhất); None nếu không có."""
        ...

    def undo_plan(self, target: str) -> UndoPlan | None:
        """rollout_undo: revision hiện tại + revision ngay trước còn ReplicaSet; None nếu không có revision trước."""
        ...

    def deployment_info(self, target: str) -> DeploymentInfo | None:
        """Blast radius (G5-35): replicas, strategy, readinessProbe, lần rollout gần nhất. Chỉ đọc; None nếu lỗi."""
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
    if proposal.action == "rollout_undo" and not undo_pinned(proposal):
        raise ActionNotAllowedError("rollout_undo cần revision đích (revision trước) đã chốt")
    if proposal.action != "rollout_undo" and (proposal.revision, proposal.from_revision) != (None, None):
        raise ActionNotAllowedError(f"{proposal.action} không nhận revision")


class PodNotOwnedError(LookupError):
    """Pod không còn / không thuộc Deployment target: dry-run lỗi, không xoá gì."""

    code = "pod_gone"


def pod_gone_message(pod: str | None, target: str, current: list[str]) -> str:
    """Lời báo khi pod đã chốt lúc tạo đề xuất không còn (G6-17): nói nguyên nhân thường gặp và pod đang có."""
    now = ", ".join(current[:3]) + (" …" if len(current) > 3 else "") if current else "không có pod nào"
    return (f"pod {pod} không còn trong deployment {target}: đã bị xoá hoặc thay bằng pod mới (Deployment tự tạo lại "
            f"khi pod crash / restart, hoặc một thao tác khác vừa chạy). Pod hiện có: {now}")


class UndoStaleError(LookupError):
    """rollout_undo: Deployment không còn ở revision đã chốt, hoặc revision đích không còn / không còn là revision
    ngay trước. Dry-run lỗi, không đổi gì."""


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

    # ----- blast radius (G5-35, chỉ đọc) -----
    def deployment_info(self, target: str) -> DeploymentInfo | None:
        try:
            dep, cur, owned = self._revisions(target)
        except Exception as e:
            logger.warning("Không đọc được Deployment %s cho blast radius: %s", target, e)
            return None
        return deployment_info_of(dep, cur, owned)

    # ----- dry-run -----
    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        try:
            if proposal.action == "delete_pod":
                pod = self._owned_pod(proposal)
                self._delete_pod(pod, dry_run=True)
                return DryRunResult(ok=True, output=f'pod "{proposal.pod}" deleted (server dry run)')
            if proposal.action == "rollout_undo":
                _, template = self._undo_source(proposal)
                self._patch_undo(proposal, template, dry_run=True)
                return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} rolled back "
                                    f"(revision {proposal.from_revision} → {proposal.revision}) (server dry run)")
            self._apply(proposal, dry_run=True)
        except Exception as e:  # ApiException 403/404/422, mạng, pod không thuộc target...
            return DryRunResult(ok=False, output=_api_error(e, proposal), code=_error_code(e, proposal))
        verb = "restarted" if proposal.action == "rollout_restart" else f"scaled to {proposal.replicas}"
        return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} {verb} (server dry run)")

    # ----- thực thi -----
    def execute(self, proposal: Proposal) -> ExecutionResult:
        guard(proposal)
        if proposal.action == "delete_pod":
            return self._execute_delete_pod(proposal)
        if proposal.action == "rollout_undo":
            return self._execute_undo(proposal)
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

    def _execute_undo(self, proposal: Proposal) -> ExecutionResult:
        """Quay về revision đã chốt; rollout lỗi → áp lại template trước undo; lỗi tiếp → escalate."""
        what = f"rollout undo {proposal.target} (revision {proposal.from_revision} → {proposal.revision})"
        try:
            dep, template = self._undo_source(proposal)  # kiểm lại revision ngay trước khi chạy (TOCTOU)
            before = _to_dict(dep.spec.template)
            self._patch_undo(proposal, template, dry_run=True)
            self._patch_undo(proposal, template, dry_run=False)
        except Exception as e:
            return ExecutionResult("escalated", f"Không thực thi được: {_api_error(e, proposal)}",
                                   error=str(e)[:500], finished_at=_now())
        ok, detail = self._wait_rollout(proposal.target)
        if ok:
            return ExecutionResult("executed", f"{what}: {detail}", finished_at=_now())
        logger.warning("rollout undo %s lỗi: %s", proposal.target, detail)
        try:
            self.apps.patch_namespaced_deployment(
                proposal.target, self.namespace, [{"op": "replace", "path": "/spec/template", "value": before}],
                _content_type=JSON_PATCH)
            back_ok, back = self._wait_rollout(proposal.target)
        except Exception as e:
            back_ok, back = False, _api_error(e, proposal)
        if back_ok:
            return ExecutionResult("rolled_back", f"{what} lỗi ({detail}); đã áp lại template trước undo "
                                   f"(revision {proposal.from_revision}).", error=detail, finished_at=_now())
        return ExecutionResult("escalated", f"{what} lỗi ({detail}) và áp lại template cũ cũng lỗi ({back}). "
                               "Cần người xử lý.", error=f"{detail}; rollback: {back}", finished_at=_now())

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

    def _patch_undo(self, proposal: Proposal, template: dict, *, dry_run: bool) -> None:
        kw = {"dry_run": "All"} if dry_run else {}
        self.apps.patch_namespaced_deployment(proposal.target, self.namespace,
                                              undo_patch(template, proposal.from_revision),
                                              _content_type=JSON_PATCH, **kw)

    def _revisions(self, target: str):
        """(Deployment, revision hiện tại, ReplicaSet do Deployment sở hữu sắp theo revision)."""
        dep = self.apps.read_namespaced_deployment(target, self.namespace)
        labels = (dep.spec.selector.match_labels or {}) if dep.spec.selector else {}
        if not labels:
            return dep, revision_of(dep), []
        selector = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        owned = [rs for rs in self.apps.list_namespaced_replica_set(self.namespace, label_selector=selector).items
                 if _controller(rs.metadata, "Deployment") == target]
        return dep, revision_of(dep), sorted(owned, key=revision_of)

    def undo_plan(self, target: str) -> UndoPlan | None:
        try:
            _, cur, owned = self._revisions(target)
        except Exception as e:
            logger.warning("Không đọc được revision của %s: %s", target, e)
            return None
        prev = [rs for rs in owned if 0 < revision_of(rs) < cur]
        current = next((rs for rs in owned if revision_of(rs) == cur), None)
        if not prev or current is None:
            return None
        _, diff = template_diff(current, prev[-1])
        return UndoPlan(cur, revision_of(prev[-1]), diff[:500])

    def _undo_source(self, proposal: Proposal):
        """(Deployment, template đích) nếu Deployment vẫn ở `from_revision` và `revision` vẫn là revision ngay trước."""
        dep, cur, owned = self._revisions(proposal.target)
        if cur != proposal.from_revision:
            raise UndoStaleError(f"deployment {proposal.target} đang ở revision {cur}, đề xuất chốt "
                                 f"{proposal.from_revision}: đã có thay đổi khác, cần tạo đề xuất mới")
        prev = [rs for rs in owned if 0 < revision_of(rs) < cur]
        if not prev or revision_of(prev[-1]) != proposal.revision:
            raise UndoStaleError(f"revision {proposal.revision} không còn là revision ngay trước của {proposal.target}")
        template = _to_dict(prev[-1].spec.template)
        if not template:
            raise UndoStaleError(f"ReplicaSet revision {proposal.revision} không có pod template")
        return dep, undo_template(template)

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
        pods = self._deployment_pods(proposal.target)
        for pod in pods:
            if pod.metadata.name == proposal.pod:
                return pod
        raise PodNotOwnedError(pod_gone_message(proposal.pod, proposal.target, sorted(p.metadata.name for p in pods)))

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


def deployment_info_of(dep, cur: int, owned: list) -> DeploymentInfo:
    """V1Deployment (+ ReplicaSet do nó sở hữu, sắp theo revision) → `DeploymentInfo`. Hàm thuần để test."""
    spec_replicas = dep.spec.replicas if dep.spec.replicas is not None else 1
    strategy = dep.spec.strategy
    kind = (strategy.type if strategy else None) or "RollingUpdate"
    ru = strategy.rolling_update if strategy else None
    surge = resolve_int_or_percent(ru.max_surge if ru else None, spec_replicas, round_up=True)
    unavailable = resolve_int_or_percent(ru.max_unavailable if ru else None, spec_replicas, round_up=False)
    if kind == "RollingUpdate" and surge == 0 and unavailable == 0:
        unavailable = 1  # như Deployment controller: không thể cả hai bằng 0
    pod_spec = dep.spec.template.spec if dep.spec.template else None
    containers = (pod_spec.containers or []) if pod_spec else []
    rp = containers[0].readiness_probe if containers else None
    probe = Probe(rp.initial_delay_seconds or 0, rp.period_seconds or 10, rp.success_threshold or 1) if rp else None
    return DeploymentInfo(
        replicas=spec_replicas,
        ready=(dep.status.ready_replicas or 0) if dep.status else 0,
        strategy=kind,
        max_surge=surge if kind == "RollingUpdate" else 0,
        max_unavailable=unavailable if kind == "RollingUpdate" else spec_replicas,
        probe=probe,
        last_rollout=last_rollout(dep, cur, owned),
    )


def last_rollout(dep, cur: int, owned: list) -> LastRollout | None:
    """Thời gian lần rollout gần nhất: ReplicaSet revision `cur` tạo lúc nào → Deployment báo `Progressing` với reason
    `NewReplicaSetAvailable` (lastUpdateTime) và message nêu đúng ReplicaSet đó. Bỏ qua (None) khi: revision 1 (lần
    tạo Deployment, gồm cả kéo image), ReplicaSet được dùng lại sau undo (annotation `revision-history`:
    creationTimestamp là lúc tạo lần đầu), rollout chưa xong, hoặc khoảng thời gian bất thường (≤ 0 hay > 1 giờ)."""
    if cur <= 1:
        return None
    rs = next((r for r in owned if revision_of(r) == cur), None)
    if rs is None or (rs.metadata.annotations or {}).get(REVISION_HISTORY):
        return None
    created = rs.metadata.creation_timestamp
    cond = next((c for c in (dep.status.conditions or []) if c.type == "Progressing"), None) if dep.status else None
    if created is None or cond is None or cond.reason != "NewReplicaSetAvailable" or cond.last_update_time is None:
        return None
    if f'"{rs.metadata.name}"' not in (cond.message or ""):  # message: ReplicaSet "<tên>" has successfully progressed.
        return None
    seconds = (cond.last_update_time - created).total_seconds()
    if not 0 < seconds <= 3600:
        return None
    return LastRollout(seconds=seconds, revision=cur)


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


def _to_dict(obj) -> dict:
    """Model của kubernetes client (hoặc dict trong test) → dict khoá camelCase như JSON của API."""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    from kubernetes import client

    return client.ApiClient().sanitize_for_serialization(obj)


def _error_code(e: Exception, proposal: Proposal) -> str | None:
    """Mã lỗi đã biết cho UI (G6-17); chỉ delete_pod có pod chốt sẵn nên chỉ nó có pod_gone / pod_replaced."""
    if proposal.action != "delete_pod":
        return None
    if isinstance(e, PodNotOwnedError) or getattr(e, "status", None) == 404:
        return "pod_gone"
    if getattr(e, "status", None) == 409:
        return "pod_replaced"
    return None


def _api_error(e: Exception, proposal: Proposal) -> str:
    if isinstance(e, (PodNotOwnedError, UndoStaleError)):
        return str(e)
    if getattr(e, "status", None) == 422 and proposal.action == "rollout_undo":
        return f"API server từ chối patch (deployment {proposal.target} đã đổi revision hoặc template không hợp lệ)"
    status = getattr(e, "status", None)
    if status == 404:
        if proposal.action == "delete_pod":
            return (f"pod {proposal.pod} hoặc deployment {proposal.target} không còn trong {proposal.namespace} "
                    "(pod thường đã bị xoá / thay bằng pod mới)")
        return f"deployment {proposal.target} không tồn tại trong {proposal.namespace}"
    if status == 409 and proposal.action == "delete_pod":
        return (f"pod {proposal.pod} đã bị thay bằng pod khác trùng tên (UID đổi), không xoá; "
                "Deployment đã tạo lại pod")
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
        self.revisions: dict[str, int] = {}  # rollout_undo: mỗi deployment bắt đầu ở revision 2 (có revision 1 trước)
        self.calls: list[tuple[str, str, str]] = []  # (dry_run|execute, action, target)

    def select_pod(self, target: str) -> str | None:
        return None if target in self.missing else f"{target}-fake-0"

    def undo_plan(self, target: str) -> UndoPlan | None:
        if target in self.missing:
            return None
        cur = self.revisions.get(target, 2)
        return UndoPlan(cur, cur - 1, "server: env -FAKE_FLAG") if cur > 1 else None

    def deployment_info(self, target: str) -> DeploymentInfo | None:
        if target in self.missing:
            return None
        n = self.replicas.get(target, 1)
        return DeploymentInfo(replicas=n, ready=n, max_surge=1, max_unavailable=0, probe=Probe(0, 10, 1))

    def dry_run(self, proposal: Proposal) -> DryRunResult:
        guard(proposal)
        self.calls.append(("dry_run", proposal.action, proposal.target))
        if proposal.target in self.missing:
            return DryRunResult(ok=False, output=f"deployment {proposal.target} không tồn tại trong {proposal.namespace}")
        if proposal.action == "rollout_undo":
            cur = self.revisions.get(proposal.target, 2)
            if (proposal.from_revision, proposal.revision) != (cur, cur - 1):
                return DryRunResult(ok=False, output=f"deployment {proposal.target} đang ở revision {cur}, đề xuất "
                                    f"chốt {proposal.from_revision} → {proposal.revision}")
            return DryRunResult(ok=True, output=f"deployment.apps/{proposal.target} rolled back "
                                f"(revision {cur} → {cur - 1}) (fake dry run)")
        if proposal.action == "delete_pod":
            current = self.select_pod(proposal.target)
            if proposal.pod != current:
                return DryRunResult(ok=False, code="pod_gone",
                                    output=pod_gone_message(proposal.pod, proposal.target, [current] if current else []))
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
        if proposal.action == "rollout_undo":
            self.revisions[proposal.target] = self.revisions.get(proposal.target, 2) + 1
        return ExecutionResult("executed", f"(fake) {proposal.action} {proposal.target} xong", previous, finished_at=_now())


@lru_cache
def get_executor() -> Executor:
    mode = get_settings().executor_mode
    logger.info("executor mode: %s", mode)
    return K8sExecutor() if mode == "k8s" else FakeExecutor()
