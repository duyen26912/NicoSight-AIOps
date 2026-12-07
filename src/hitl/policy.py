"""Policy xác định cho đề xuất (MVP-06, PRD F4/F5). Code thuần, không LLM, không I/O.

- Allowlist (nguồn: `src/models/proposal.py`): `rollout_restart`, `scale` 1–3 replica, `delete_pod` đúng 1 pod,
  `rollout_undo` về đúng revision ngay trước (G5-27: `revision` < `from_revision`, backend chốt); chỉ
  MỘT namespace (`allowed_namespace()` theo app profile, G4-20; mặc định `boutique`), target là tên Deployment hợp lệ
  và không bị app profile cấm với hành động đó (`protected_reason`, G4-16).
- RBAC: SRE tạo / gửi duyệt; chỉ Team Lead approve / reject; `agent` chỉ được tạo draft.
- SoD: người duyệt khác requester (kiểm TRƯỚC vai trò để thông báo rõ "tự duyệt").
- Hết hạn: `pending` quá `APPROVAL_TTL_MINUTES` (15 phút) kể từ submit → `expired`, approve trả 410.
- Incident Commander (G5-21): mỗi incident 0 hoặc 1 IC, chỉ role SRE (IC gửi đề xuất, Team Lead duyệt: SoD). SRE nhận
  khi chưa có IC; IC hiện tại chuyển cho SRE khác, Team Lead giao / gán lại; chuyển bắt buộc lý do. Chỉ IC được
  gửi duyệt đề xuất của incident; chưa có IC thì người gửi duyệt tự thành IC (`check_submit_commander`).

Mỗi hàm `check_*` raise `PolicyError(status, code, message)`; tầng gọi ghi audit rồi map sang HTTP.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from src.models.incident import CLOSED_STATUSES
from src.models.proposal import (
    ALLOWED_ACTIONS,
    APPROVAL_TTL_MINUTES,
    Proposal,
    ProposalCreate,
    allowed_namespace,
    check_params,
    protected_reason,
    undo_pinned,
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
    revs = (getattr(p, "revision", None), getattr(p, "from_revision", None))
    if p.action != "rollout_undo" and revs != (None, None):
        raise PolicyError(403, "ACTION_NOT_ALLOWED", f"{p.action} không nhận revision")


def check_ready(p: Proposal) -> None:
    """delete_pod phải chốt đúng 1 pod trước khi gửi duyệt / thực thi (backend điền lúc tạo nếu SRE để trống)."""
    check_action(p)
    if p.action == "delete_pod" and not p.pod:
        raise PolicyError(403, "ACTION_NOT_ALLOWED", "delete_pod cần đúng 1 pod")
    if p.action == "rollout_undo" and not undo_pinned(p):
        raise PolicyError(403, "ACTION_NOT_ALLOWED", "rollout_undo cần revision đích (revision trước) đã chốt")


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


# ---------------- Incident Commander (G5-21) ----------------
COMMANDER_ROLE = "sre"
MIN_REASON = 3


def check_claim(actor: str, role: str, commander: str | None) -> None:
    """SRE nhận IC. Hai người nhận cùng lúc: tầng gọi kiểm dưới khoá nên người sau thấy `commander` đã có."""
    if actor == AGENT_ACTOR:
        raise PolicyError(403, "ROLE_FORBIDDEN", "Agent không bao giờ làm Incident Commander")
    _require_role(role, COMMANDER_ROLE, what="làm Incident Commander")
    if commander == actor:
        raise PolicyError(409, "INVALID_STATE", "Bạn đang là Incident Commander của incident này")
    if commander is not None:
        raise PolicyError(409, "COMMANDER_TAKEN", f"Incident đã có Incident Commander: {commander}")


def check_transfer(actor: str, role: str, commander: str | None, to: str, to_role: str | None, reason: str) -> None:
    """Chuyển IC: IC hiện tại (SRE) hoặc Team Lead (giao / gán lại, kể cả khi chưa có IC). Người nhận phải là SRE."""
    if actor == AGENT_ACTOR:
        raise PolicyError(403, "ROLE_FORBIDDEN", "Agent không bao giờ giao Incident Commander")
    if role != "lead":
        _require_role(role, COMMANDER_ROLE, "lead", what="chuyển Incident Commander")
        if commander != actor:
            raise PolicyError(403, "NOT_COMMANDER", "Chỉ Incident Commander hiện tại hoặc Team Lead được chuyển IC")
    if len((reason or "").strip()) < MIN_REASON:
        raise PolicyError(422, "VALIDATION_ERROR", f"Chuyển Incident Commander cần lý do (≥ {MIN_REASON} ký tự)")
    if to_role != COMMANDER_ROLE:
        raise PolicyError(422, "VALIDATION_ERROR", f"{to!r} không phải tài khoản SRE: chỉ SRE làm Incident Commander")
    if to == commander:
        raise PolicyError(409, "INVALID_STATE", f"{to} đang là Incident Commander")


def check_commander_open(status: str) -> None:
    """IC chỉ có nghĩa khi incident còn mở (v2.41): incident đã xử lý xong (`resolved`) không còn đề xuất để gửi duyệt,
    nên không nhận / chuyển IC nữa. rejected / expired / failed vẫn mở (còn tạo đề xuất mới, xử lý tay) nên vẫn có IC."""
    if status in CLOSED_STATUSES:
        raise PolicyError(409, "INVALID_STATE", "Incident đã xử lý xong: không cần nhận / chuyển Incident Commander")


def check_submit_commander(actor: str, commander: str | None) -> None:
    """Chỉ IC gửi duyệt. `commander is None` hợp lệ: tầng gọi giao IC cho người gửi trong cùng khoá."""
    if commander is not None and commander != actor:
        raise PolicyError(
            403, "NOT_COMMANDER", f"Chỉ Incident Commander ({commander}) được gửi duyệt đề xuất của incident này"
        )


def is_expired(p: Proposal, now: datetime) -> bool:
    return p.status == "pending" and p.expires_at is not None and now >= p.expires_at
