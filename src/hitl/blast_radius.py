"""Phạm vi ảnh hưởng + ước lượng thời gian của một đề xuất HITL (G5-35, PRD F5 P1). Code thuần, không LLM, không I/O.

Trả lời câu người duyệt hỏi trước khi bấm Duyệt: "chạy bây giờ thì ảnh hưởng những gì, bao lâu xong?". Mỗi con số kèm
**cơ sở tính**; thiếu dữ liệu thì nói thiếu (không % traffic, không con số thời gian không có căn cứ).

- **Service bị ảnh hưởng**: caller bắc cầu của target (`ServiceGraph.upstream_closure`) trên topology live đã bù cạnh
  tĩnh của app profile; không có topology live thì chỉ call graph tĩnh.
- **Số pod**: restart / undo thay mọi replica; delete_pod 1 pod; scale số pod trước → sau.
- **Có rớt request không**: từ `strategy` (rollingUpdate maxSurge / maxUnavailable, Recreate) + readinessProbe, ghi rõ
  giả định "probe phản ánh đúng".
- **Bao lâu xong** (ưu tiên theo thứ tự): (1) median `finished_at − decided_at` của các đề xuất đã `executed` cùng
  target + action (đo đúng thứ được ước lượng: executor chờ rollout xong mới đặt `finished_at`); (2) lần rollout gần
  nhất của Deployment đọc từ K8s (ReplicaSet mới nhất tạo lúc nào → điều kiện `Progressing/NewReplicaSetAvailable`),
  chỉ restart / undo; (3) ước lượng thô từ readinessProbe; không đủ dữ liệu thì để trống.

Chỉ là thông tin cho người duyệt: không đổi policy / allowlist / SoD, tính lỗi không chặn hay cho phép thao tác nào.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median

from src.evidence.topology import ServiceGraph
from src.models.proposal import BlastRadius, Proposal, stateful_targets

HISTORY_MAX = 10  # chỉ lấy tối đa 10 lần gần nhất: hệ thống thay đổi theo thời gian


@dataclass(frozen=True)
class Probe:
    """readinessProbe của container đầu tiên (giây)."""

    initial_delay: int = 0
    period: int = 10
    success_threshold: int = 1


@dataclass(frozen=True)
class LastRollout:
    """Lần rollout gần nhất đọc từ K8s: ReplicaSet `revision` tạo → Deployment báo NewReplicaSetAvailable."""

    seconds: float
    revision: int


@dataclass(frozen=True)
class DeploymentInfo:
    """Những gì blast radius cần về Deployment target (executor đọc từ K8s, chỉ đọc)."""

    replicas: int
    ready: int
    strategy: str = "RollingUpdate"  # RollingUpdate | Recreate
    max_surge: int = 1  # đã quy ra số pod theo `spec.replicas` (như Deployment controller)
    max_unavailable: int = 0
    probe: Probe | None = None
    last_rollout: LastRollout | None = None


def resolve_int_or_percent(value, replicas: int, *, round_up: bool) -> int:
    """IntOrString của rollingUpdate → số pod. maxSurge làm tròn lên, maxUnavailable làm tròn xuống (như K8s)."""
    if value is None:
        value = "25%"  # mặc định của K8s
    if isinstance(value, str) and value.endswith("%"):
        try:
            pct = float(value[:-1])
        except ValueError:
            return 0
        raw = replicas * pct / 100
        return math.ceil(raw) if round_up else math.floor(raw)
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


# ---------------- service ----------------
def affected_services(target: str, graph: ServiceGraph, *, live: bool) -> tuple[list[str], str]:
    callers = graph.upstream_closure(target)
    scope = callers | {target}
    static = sum(1 for (c, s), e in graph.edges.items() if e.static and s in scope and c in scope | {"user"})
    if live:
        basis = "topology live (trace)" + (f" + {static} cạnh tĩnh của app profile" if static else "")
    else:
        basis = "chỉ call graph tĩnh của app profile (không đọc được topology live)"
    return sorted(callers), basis


# ---------------- pod + gián đoạn ----------------
def _pods(p: Proposal, dep: DeploymentInfo | None) -> tuple[int | None, int | None]:
    if p.action == "delete_pod":
        return 1, None
    if dep is None:
        return None, p.replicas if p.action == "scale" else None
    if p.action == "scale":
        return dep.replicas, p.replicas
    return dep.replicas, None


def disruption(p: Proposal, dep: DeploymentInfo | None) -> tuple[str, str]:
    """("none" | "brief" | "unknown", cơ sở)."""
    stateful = p.target in stateful_targets()
    if dep is None:
        return "unknown", "không đọc được Deployment"
    probe_note = "giả định readinessProbe phản ánh đúng"
    if p.action == "scale":
        want = p.replicas or 0
        if want > dep.replicas:
            return "none", f"tăng {dep.replicas} → {want} pod, pod cũ vẫn phục vụ"
        if want < dep.replicas:
            return "brief", f"giảm {dep.replicas} → {want} pod: request đang chạy trên pod bị gỡ có thể rớt"
        return "none", f"giữ {want} pod, không đổi gì"
    if p.action == "delete_pod":
        if dep.replicas <= 1:
            return "brief", "pod duy nhất bị xoá: không còn pod phục vụ tới khi pod mới Ready"
        return "none", f"còn {dep.replicas - 1}/{dep.replicas} pod phục vụ trong lúc chờ pod mới ({probe_note})"
    # rollout_restart / rollout_undo: thay mọi pod
    if stateful:
        return "brief", "service có trạng thái (emptyDir): pod mới bắt đầu với dữ liệu trống"
    if dep.strategy == "Recreate":
        return "brief", "strategy Recreate: tắt hết pod cũ rồi mới tạo pod mới"
    if dep.probe is None:
        return "unknown", "không có readinessProbe: pod mới có thể nhận request trước khi sẵn sàng"
    serving = dep.replicas - dep.max_unavailable
    rule = f"rollingUpdate maxSurge={dep.max_surge}, maxUnavailable={dep.max_unavailable}"
    if dep.max_unavailable == 0 or serving >= 1:
        how = "pod mới Ready rồi pod cũ mới tắt" if dep.max_unavailable == 0 else f"luôn còn ≥ {serving} pod phục vụ"
        return "none", f"{rule}: {how} ({probe_note}; request đang chạy trên pod cũ có thể bị cắt nếu app không tắt êm)"
    return "brief", f"{rule} với {dep.replicas} replica: có lúc không còn pod nào phục vụ"


# ---------------- thời gian ----------------
def _sign(x: int) -> int:
    return (x > 0) - (x < 0)


def _same_kind(p: Proposal, h: Proposal, current: int | None) -> bool:
    if h.target != p.target or h.action != p.action or h.id == p.id:
        return False
    if p.action == "scale":
        # Tăng và giảm replica tốn thời gian rất khác nhau. Chiều của đề xuất so với số replica HIỆN TẠI (đọc từ
        # Deployment): `previous_replicas` chỉ được ghi lúc thực thi, lúc tạo còn trống.
        if current is None or h.previous_replicas is None or h.replicas is None or p.replicas is None:
            return False
        want = _sign(p.replicas - current)
        return want != 0 and want == _sign(h.replicas - h.previous_replicas)
    return True


def history_durations(p: Proposal, history: Iterable[Proposal], current: int | None = None) -> list[float]:
    """Thời lượng các lần cùng target + action đã chạy qua HITL. `current`: số replica hiện tại (cần cho scale)."""
    done = [h for h in history
            if h.status == "executed" and h.decided_at and h.finished_at and _same_kind(p, h, current)]
    done.sort(key=lambda h: h.finished_at, reverse=True)
    out = [(h.finished_at - h.decided_at).total_seconds() for h in done[:HISTORY_MAX]]
    return [s for s in out if s > 0]


ACTION_VERB = {"rollout_restart": "restart", "scale": "scale", "delete_pod": "xoá pod", "rollout_undo": "undo"}


def time_estimate(p: Proposal, dep: DeploymentInfo | None, history: Iterable[Proposal]) -> tuple[int | None, str, int]:
    """(giây, cơ sở, số mẫu)."""
    if p.action == "scale" and dep is not None and p.replicas == dep.replicas:
        return None, f"giữ nguyên {dep.replicas} replica: không có gì phải chờ", 0
    durations = history_durations(p, history, dep.replicas if dep is not None else None)
    verb = ACTION_VERB.get(p.action, p.action)
    if durations:
        n = len(durations)
        sec = round(median(durations))
        basis = f"median {n} lần {verb} {p.target} trước qua HITL" if n > 1 else f"lần {verb} {p.target} trước qua HITL"
        return sec, basis, n
    if dep is None:
        return None, "thiếu dữ liệu: chưa có lần chạy trước và không đọc được Deployment", 0
    if p.action == "scale" and (p.replicas or 0) <= dep.replicas:
        return None, "giảm replica: không có pod mới phải chờ Ready", 0
    if p.action in ("rollout_restart", "rollout_undo") and dep.last_rollout is not None:
        lr = dep.last_rollout
        return round(lr.seconds), f"lần rollout gần nhất của {p.target} (revision {lr.revision}, 1 mẫu, đọc từ K8s)", 1
    if dep.probe is None:
        return None, "thiếu dữ liệu: chưa có lần chạy trước, không có readinessProbe", 0
    per_wave = dep.probe.initial_delay + dep.probe.period * max(1, dep.probe.success_threshold)
    if p.action in ("rollout_restart", "rollout_undo") and dep.strategy != "Recreate":
        step = dep.max_surge or dep.max_unavailable or 1
        waves = max(1, math.ceil(dep.replicas / step))
    else:
        waves = 1
    detail = f"initialDelay {dep.probe.initial_delay}s + period {dep.probe.period}s × {max(1, dep.probe.success_threshold)}"
    if waves > 1:
        detail += f", {waves} đợt"
    return per_wave * waves, f"ước lượng thô từ readinessProbe ({detail})", 0


# ---------------- tổng hợp ----------------
def estimate(
    p: Proposal,
    graph: ServiceGraph,
    dep: DeploymentInfo | None,
    history: Iterable[Proposal] = (),
    *,
    live_topology: bool = False,
) -> BlastRadius:
    services, services_basis = affected_services(p.target, graph, live=live_topology)
    pods, pods_after = _pods(p, dep)
    level, level_basis = disruption(p, dep)
    seconds, est_basis, samples = time_estimate(p, dep, history)
    return BlastRadius(
        services=services,
        services_basis=services_basis,
        pods=pods,
        pods_after=pods_after,
        disruption=level,
        disruption_basis=level_basis,
        estimate_seconds=seconds,
        estimate_basis=est_basis,
        estimate_samples=samples,
    )
