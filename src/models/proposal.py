"""Đề xuất khắc phục (proposal) — contract MVP-02, hiện thực ở MVP-06 (API/policy) và MVP-07 (executor).

Vòng đời (PRD §8.3, F4/F5):

    draft ──submit (SRE, thành requester)──▶ pending ──approve (Team Lead ≠ requester)──▶ executing
      │                                         │                                          ├─▶ executed
      │                                         ├──reject (Team Lead, bắt buộc lý do)──▶ rejected
      │                                         └──quá 15 phút──▶ expired               ├─▶ rolled_back (lỗi → đã hoàn tác)
      │                                                                                  └─▶ escalated  (lỗi, cần người xử lý)

- Agent (MVP-04) tạo proposal ở trạng thái `draft` với `created_by="agent"`; SRE cũng có thể tự tạo.
- Allowlist: `rollout_restart`, `scale` (1–3 replica), `delete_pod` (1 pod, P1 F12.2, G4-16), `rollout_undo` (về đúng
  revision ngay trước, PRD E.4, G5-27; backend chốt `revision` / `from_revision` lúc tạo), chỉ MỘT namespace
  (`allowed_namespace()`, theo app profile, G4-20; mặc định `boutique`), trừ các cặp (target, action) trong
  `protected_targets()` của app profile. Kiểm bằng code ở `src/hitl/`, không bao giờ bằng LLM; AI không bao giờ
  approve. File này là nguồn DUY NHẤT của allowlist: `hitl/policy.py`, `hitl/executor.py` import từ đây;
  `web/app/incidents/[id]/prechecks.ts` là bản mirror (test `test_allowlist_single_source` giữ đồng bộ).
- Approve trả về ngay với `status="executing"`; theo dõi rollout chạy nền, dashboard poll lại để thấy kết quả.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal, get_args
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from src.app_profile import allowed_namespace, get_profile

ProposalAction = Literal["rollout_restart", "scale", "delete_pod", "rollout_undo"]
ProposalStatus = Literal["draft", "pending", "executing", "executed", "rejected", "expired", "rolled_back", "escalated"]
CheckOutcome = Literal["pass", "fail", "not_run"]  # not_run (G6-17): bước sau không chạy vì bước trước đã chặn

SCALE_MIN, SCALE_MAX = 1, 3
APPROVAL_TTL_MINUTES = 15
ALLOWED_ACTIONS: frozenset[str] = frozenset(get_args(ProposalAction))

# Target cấm theo hành động (G4-16) và target có trạng thái: nay khai trong app profile (G4-20, profiles/*.yaml).
# Tên hợp lệ, dry-run vẫn đạt, nên phải chặn bằng policy.


def protected_targets() -> dict[str, frozenset[str]]:
    """{target: hành động bị cấm} của app profile hiệu lực."""
    return {t: spec.actions for t, spec in get_profile().protected_targets.items()}


def stateful_targets() -> frozenset[str]:
    """Target mà restart làm mất dữ liệu (kế hoạch rollback cảnh báo)."""
    return get_profile().stateful_targets


def protected_reason(action: str, target: str) -> str | None:
    """Lý do cấm (action, target), None nếu được phép. Dùng chung cho policy, executor và agent."""
    spec = get_profile().protected_targets.get(target)
    if spec is not None and action in spec.actions:
        return spec.reason.replace("{action}", action).replace("{target}", target)
    return None


def check_params(action: str, replicas: int | None, pod: str | None = None) -> None:
    """Tham số khớp hành động. Raise ValueError (pydantic → 422)."""
    if action == "scale":
        if replicas is None or not SCALE_MIN <= replicas <= SCALE_MAX:
            raise ValueError(f"scale cần replicas trong [{SCALE_MIN}, {SCALE_MAX}]")
    elif replicas is not None:
        raise ValueError(f"{action} không nhận replicas")
    if pod is not None and action != "delete_pod":
        raise ValueError(f"{action} không nhận pod")


def undo_pinned(p) -> bool:
    """rollout_undo đã chốt (G5-27): hai số nguyên dương, đích nhỏ hơn hiện tại (chỉ quay lùi)."""
    rev, cur = getattr(p, "revision", None), getattr(p, "from_revision", None)
    return isinstance(rev, int) and isinstance(cur, int) and 0 < rev < cur


def utcnow() -> datetime:
    return datetime.now(UTC)


DryRunPhase = Literal["create", "recheck"]


DryRunErrorCode = Literal["pod_gone", "pod_replaced"]


class DryRunResult(BaseModel):
    """Kết quả `--dry-run=server` (patch với dryRun=All)."""

    ok: bool
    output: str = Field(default="", description="Thông điệp từ API server, vd. 'deployment.apps/paymentservice restarted (server dry run)'")
    # G6-17: người duyệt cần biết kết quả này của lúc nào (lúc tạo đề xuất hay lần kiểm lại ngay trước khi chạy).
    at: datetime | None = Field(default=None, description="Lúc chạy dry-run; null = đề xuất tạo trước G6-17")
    phase: DryRunPhase | None = Field(default=None, description="create = lúc tạo đề xuất; recheck = lúc duyệt")
    code: DryRunErrorCode | None = Field(
        default=None,
        description="Lỗi đã biết (do code gán, không lấy từ chữ): pod_gone = pod đã chốt không còn trong Deployment; "
        "pod_replaced = trùng tên nhưng UID khác. UI dùng để gợi ý bước tiếp (tạo đề xuất mới chọn pod hiện tại)",
    )


class Recheck(BaseModel):
    """Kiểm tra lại ngay trước khi thực thi (lúc approve). Policy chặn thì dry-run `not_run` (không chạy)."""

    policy: CheckOutcome
    dry_run: CheckOutcome
    reason: str | None = Field(default=None, max_length=1000, description="G6-17: vì sao bị chặn (policy / executor / "
                               "dry-run); null khi đạt")


Disruption = Literal["none", "brief", "unknown"]


class BlastRadius(BaseModel):
    """Phạm vi ảnh hưởng + ước lượng thời gian (P1, G5-35; `src/hitl/blast_radius.py`). Chỉ là thông tin cho người
    duyệt, không ảnh hưởng policy. Mỗi con số kèm cơ sở tính; thiếu dữ liệu thì trường số để null và cơ sở nói thiếu."""

    services: list[str] = Field(default_factory=list, description="Service gọi tới target (bắc cầu) theo topology")
    services_basis: str = Field(default="", description="Nguồn topology: live (trace) + cạnh tĩnh, hay chỉ call graph tĩnh")
    pods: int | None = Field(default=None, ge=0, description="Số pod bị ảnh hưởng (scale: số pod hiện tại); null = "
                             "không đọc được Deployment")
    pods_after: int | None = Field(default=None, ge=0, description="Chỉ scale: số pod sau khi chạy")
    disruption: Disruption = Field(default="unknown", description="Có rớt request không: none | brief | unknown")
    disruption_basis: str = Field(default="", description="Vì sao (strategy, readinessProbe, giả định)")
    estimate_seconds: int | None = Field(default=None, ge=0, description="Ước lượng thời gian chạy xong (giây); null = "
                                         "thiếu dữ liệu")
    estimate_basis: str = Field(default="", description="Cơ sở: median các lần trước qua HITL / lần rollout gần nhất "
                                "(K8s) / ước lượng thô từ readinessProbe / thiếu dữ liệu")
    estimate_samples: int = Field(default=0, ge=0, description="Số lần chạy thật làm căn cứ (0 = ước lượng thô)")
    computed_at: datetime | None = Field(default=None, description="G6-17: lúc tính (tạo đề xuất, tính lại khi gửi "
                                         "duyệt); null = đề xuất tạo trước G6-17")


class ProposalCreate(BaseModel):
    """Body của POST /incidents/{id}/proposals."""

    action: ProposalAction
    target: str = Field(..., min_length=1, description="Tên Deployment trong namespace của app (allowlist), vd. paymentservice")
    replicas: int | None = Field(default=None, description="Bắt buộc với scale (1–3); để trống với hành động khác")
    pod: str | None = Field(
        default=None,
        max_length=253,
        description="Chỉ với delete_pod: tên pod (thuộc Deployment `target`) sẽ bị xoá. Để trống thì backend chọn "
        "lúc tạo đề xuất (pod chưa Ready → nhiều restart nhất → cũ nhất); người duyệt thấy đúng tên pod.",
    )

    @model_validator(mode="after")
    def _params_match_action(self) -> ProposalCreate:
        check_params(self.action, self.replicas, self.pod)
        return self


class ApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=500)


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=1000, description="Bắt buộc; được lưu vào memory (RAG) để agent học")


class Proposal(ProposalCreate):
    """Một đề xuất, trả về cho mọi endpoint /proposals (FE thay nguyên object sau mỗi thao tác)."""

    id: str = Field(default_factory=lambda: "p_" + uuid4().hex[:8])
    incident_id: str
    # Luôn do backend đặt theo app profile lúc tạo (body không có trường này). Không còn Literal (G4-20): giá trị lạ
    # (DB bị sửa tay, profile đổi) vẫn parse được nhưng policy + executor chặn khi khác `allowed_namespace()`.
    namespace: str = Field(default_factory=allowed_namespace)
    status: ProposalStatus = "draft"
    created_by: str = Field(..., description="'agent' hoặc username của SRE tự tạo")
    rationale: str = Field(default="", max_length=2000, description="Vì sao đề xuất (lấy từ kết luận RCA)")
    previous_replicas: int | None = Field(default=None, description="Số replica trước khi scale, dùng để rollback")
    current_replicas: int | None = Field(default=None, description="G6-17, chỉ scale: số replica đọc từ Deployment lúc "
                                         "tạo đề xuất (người duyệt thấy \"N → M\"); previous_replicas ghi lúc thực thi")
    evidence_ids: list[str] = Field(default_factory=list, description="G6-17: ID bằng chứng làm căn cứ (đề xuất của "
                                    "agent: bằng chứng của kết luận; rollout_undo: thay đổi c-N được trích)")
    diagnosed_at: datetime | None = Field(default=None, description="G6-17: lúc xong lần chẩn đoán sinh ra đề xuất; "
                                          "chẩn đoán lại dùng lại đề xuất cũ thì khác rca.finished_at")
    # G5-27: chỉ với rollout_undo, do backend chốt lúc tạo (body không có các trường này: client không chọn revision).
    from_revision: int | None = Field(default=None, description="rollout_undo: revision hiện tại lúc tạo; thực thi chỉ "
                                      "khi Deployment vẫn ở revision này (JSON patch `test`)")
    revision: int | None = Field(default=None, description="rollout_undo: revision đích = revision ngay trước from_revision")
    undo_diff: str = Field(default="", max_length=500, description="rollout_undo: thay đổi của pod template khi quay về "
                           "(image, TÊN biến env, resources; không giá trị env)")
    dry_run: DryRunResult | None = None
    rollback: str = Field(default="", description="Kế hoạch hoàn tác, đọc được cho người duyệt")
    blast_radius: BlastRadius | None = None
    requester: str | None = Field(default=None, description="SRE đã submit")
    approver: str | None = Field(default=None, description="Team Lead đã approve hoặc reject")
    comment: str | None = None
    reject_reason: str | None = None
    recheck: Recheck | None = None
    execution_output: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    submitted_at: datetime | None = None
    expires_at: datetime | None = Field(default=None, description="submitted_at + 15 phút; quá hạn → expired")
    decided_at: datetime | None = None
    finished_at: datetime | None = None
