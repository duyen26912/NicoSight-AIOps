"""Node `human_review` — cổng HITL của agent chat (G5-06).

Agent chat CHỈ ĐỌC: không có tool ghi nào để duyệt, nên cổng này không bao giờ cho chạy. Khi LLM đòi thao tác ghi
(restart, scale, kubectl, ...), allowlist đã từ chối ở `act`; node này ghi nhận lần bị chặn (log + `blocked_actions`)
rồi để LLM trả lời người dùng rằng thay đổi hệ thống phải đi qua đề xuất trên trang incident: SRE gửi duyệt, Team Lead
duyệt, policy + dry-run kiểm lại trong `src/hitl/` (cổng HITL thật của pipeline chẩn đoán).
"""

from __future__ import annotations

import logging

from src.agents.chat_state import AgentState

logger = logging.getLogger("ai20k.human_review")


async def human_review_node(state: AgentState) -> dict:
    pending = state.get("pending_action")
    if not pending:
        raise RuntimeError("human_review được gọi nhưng pending_action trống")
    tools = list(pending.get("tools", []))
    logger.warning("chat human_review — chặn yêu cầu thao tác ghi %s (chat chỉ đọc)", tools)
    return {
        "pending_action": None,
        "blocked_actions": [*state.get("blocked_actions", []), *tools],
        "stage": "human_review",
    }
