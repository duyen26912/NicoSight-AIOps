"""Policy xác định cho đề xuất (MVP-06, PRD F4/F5). Code thuần, không LLM, không I/O.

- Allowlist (nguồn: `src/models/proposal.py`): `rollout_restart`, `scale` 1–3 replica, `delete_pod` đúng 1 pod; chỉ
  MỘT namespace (`allowed_namespace()` theo app profile, G4-20; mặc định `boutique`), target là tên Deployment hợp lệ
  và không bị app profile cấm với hành động đó (`protected_reason`, G4-16).
- RBAC: SRE tạo / gửi duyệt; chỉ Team Lead approve / reject; `agent` chỉ được tạo draft.
- SoD: người duyệt khác requester (kiểm TRƯỚC vai trò để thông báo rõ "tự duyệt").
- Hết hạn: `pending` quá `APPROVAL_TTL_MINUTES` (15 phút) kể từ submit → `expired`, approve trả 410.

Mỗi hàm `check_*` raise `PolicyError(status, code, message)`; tầng gọi ghi audit rồi map sang HTTP.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from src.models.proposal import (
    ALLOWED_ACTIONS,
    APPROVAL_TTL_MINUTES,
    Proposal,
    ProposalCreate,
    allowed_namespace,
    check_params,
    protected_reason,
)

APPROVAL_TTL = timedelta(minutes=APPROVAL_TTL_MINUTES)
AGENT_ACTOR = "agent"
# Tên Deployment hợp lệ (DNS-1123 label): chặn target kiểu "../", "kube-system/x", chuỗi lạ.
_DNS1123 = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
# Tên pod (DNS-1123 subdomain, ≤ 253): Deployment sinh `<deployment>-<hash RS>-<5 ký tự>`.
_POD_NAME = re.compile(r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")

SUBMITTABLE = frozenset({"draft", "expired"})  # Hình 2: Hết hạn → Chờ duyệt (SRE gửi lại)


class PolicyError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def check_action(p: ProposalCreate | Proposal) -> None:
    """Allowlist. Kiểm lúc tạo và kiểm LẠI ngay trước khi thực thi."""
    if p.action not in ALLOWED_ACTIONS:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", f"Hành động {p.action!r} ngoài allowlist")
    allowed = allowed_namespace()
    namespace = getattr(p, "namespace", allowed)
    if namespace != allowed:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", f"Chỉ được thao tác trong namespace {allowed}")
    if not _DNS1123.match(p.target or ""):
        raise PolicyError(403, "ACTION_NOT_ALLOWED", f"Target {p.target!r} không phải tên Deployment hợp lệ")
    reason = protected_reason(p.action, p.target)
    if reason:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", reason)
    pod = getattr(p, "pod", None)
    try:  # model đã validate lúc parse; kiểm lại vì Proposal lưu trong DB có thể bị sửa tay
        check_params(p.action, p.replicas, pod)
    except ValueError as e:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", str(e)) from e
    if pod is not None and not (_POD_NAME.match(pod) and pod.startswith(f"{p.target}-")):
        raise PolicyError(403, "ACTION_NOT_ALLOWED", f"Pod {pod!r} không phải pod của Deployment {p.target}")


def check_ready(p: Proposal) -> None:
    """delete_pod phải chốt đúng 1 pod trước khi gửi duyệt / thực thi (backend điền lúc tạo nếu SRE để trống)."""
    check_action(p)
    if p.action == "delete_pod" and not p.pod:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", "delete_pod cần đúng 1 pod")


def _require_role(role: str, *allowed: str, what: str) -> None:
    if role not in allowed:
        names = " / ".join("Team Lead" if r == "lead" else r.upper() for r in allowed)
        raise PolicyError(403, "ROLE_FORBIDDEN", f"Chỉ {names} được {what}")


def check_create(actor: str, role: str) -> None:
    if actor == AGENT_ACTOR:
        return  # agent (MVP-04) chỉ tạo draft; không bao giờ submit / approve
    _require_role(role, "sre", what="tạo đề xuất")


def check_submit(actor: str, role: str, p: Proposal) -> None:
    if actor == AGENT_ACTOR:
        raise PolicyError(403, "ROLE_FORBIDDEN", "Agent không được gửi duyệt")
    _require_role(role, "sre", what="gửi duyệt")
    if p.status not in SUBMITTABLE:
        raise PolicyError(409, "INVALID_STATE", f"Chỉ gửi duyệt được đề xuất draft / expired (hiện: {p.status})")
    if p.dry_run is None or not p.dry_run.ok:
        raise PolicyError(409, "INVALID_STATE", "Dry-run chưa đạt, không gửi duyệt được")


def check_decide(actor: str, role: str, p: Proposal, now: datetime, *, verb: str) -> None:
    """Approve / reject: SoD → vai trò → trạng thái → hạn. `p` đã được `expire_if_due` cập nhật."""
    if actor == AGENT_ACTOR:
        raise PolicyError(403, "ROLE_FORBIDDEN", f"Agent không bao giờ được {verb}")
    if p.requester is not None and actor == p.requester:
        raise PolicyError(403, "SELF_APPROVAL_FORBIDDEN", "Người duyệt phải là Team Lead và khác người gửi duyệt (SoD)")
    _require_role(role, "lead", what=verb)
    if p.status == "expired" or (p.status == "pending" and is_expired(p, now)):
        raise PolicyError(410, "PROPOSAL_EXPIRED", f"Đề xuất đã hết hạn {APPROVAL_TTL_MINUTES} phút, SRE cần gửi lại")
    if p.status != "pending":
        raise PolicyError(409, "INVALID_STATE", f"Chỉ {verb} được đề xuất đang chờ duyệt (hiện: {p.status})")


def is_expired(p: Proposal, now: datetime) -> bool:
    return p.status == "pending" and p.expires_at is not None and now >= p.expires_at
