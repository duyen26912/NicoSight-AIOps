"""Kế hoạch rollback cho từng hành động (PRD §8.3, F4).

- `rollout_restart`: không đổi spec nên không có gì để hoàn tác. Theo dõi rollout; pod mới không
  lên được thì escalate cho người (executor không tự làm gì thêm).
- `scale`: nhớ số replica trước khi chạy; rollout lỗi thì scale về số cũ. Hoàn tác cũng lỗi → escalate.
- `rollout_undo` (G5-27): nhớ template trước undo; rollout lỗi thì áp lại template đó (quay về revision trước undo,
  tức bản đang lỗi nhưng vẫn chạy); áp lại cũng lỗi → escalate.
- `delete_pod` (G4-16): không hoàn tác được (pod đã xoá), ReplicaSet tự tạo pod mới; pod mới không Ready trong hạn
  → escalate.

Thực thi rollback nằm trong `executor.py` (cần danh tính ghi); file này chỉ mô tả kế hoạch để
người duyệt đọc trước khi bấm Accept.
"""

from __future__ import annotations

from src.models.proposal import ProposalAction, stateful_targets


def rollback_plan(
    action: ProposalAction, target: str, previous_replicas: int | None = None, pod: str | None = None,
    from_revision: int | None = None,
) -> str:
    if action == "rollout_restart":
        plan = (
            f"Không cần hoàn tác: restart không đổi spec của {target}. Theo dõi rollout tối đa 3 phút; "
            "pod mới không ready thì chuyển cho người xử lý (escalate)."
        )
        if target in stateful_targets():
            plan += f" CẢNH BÁO: {target} lưu dữ liệu trong emptyDir, restart làm mất toàn bộ dữ liệu (giỏ hàng)."
        return plan
    if action == "rollout_undo":
        cur = f"revision {from_revision}" if from_revision is not None else "revision hiện tại"
        plan = (
            f"Theo dõi rollout tối đa 3 phút; pod mới không ready thì áp lại template của {cur} (bản đang chạy trước "
            "undo) và theo dõi tiếp; áp lại cũng lỗi thì chuyển cho người xử lý (escalate)."
        )
        if target in stateful_targets():
            plan += f" CẢNH BÁO: {target} lưu dữ liệu trong emptyDir, undo tạo pod mới làm mất toàn bộ dữ liệu (giỏ hàng)."
        return plan
    if action == "delete_pod":
        return (
            f"Không hoàn tác được: pod {pod or '(chưa chọn)'} bị xoá, ReplicaSet của {target} tự tạo pod mới. "
            "Theo dõi tối đa 3 phút; pod mới không Ready thì chuyển cho người xử lý (escalate)."
        )
    prev = f"{previous_replicas}" if previous_replicas is not None else "số replica hiện tại"
    return f"Rollout lỗi thì scale {target} về {prev} replica; hoàn tác cũng lỗi thì escalate."
