"""State của agent chat chỉ đọc (G5-06, PRD E.8). Graph ở `chat_graph.py`.

Graph không checkpointer (G6-12): `history` (các lượt hỏi / đáp trước của cuộc) do route đọc từ Postgres
(`src/services/chat_history.py`) và đưa vào input mỗi câu hỏi; các trường còn lại là của MỘT câu hỏi, `entry` đặt.
"""

from __future__ import annotations

from typing import Literal, TypedDict

Stage = Literal[
    "guardrail",     # kiểm tra input đầu vào
    "reason",        # LLM quyết định: gọi tool hay trả lời
    "act",           # chạy tool chỉ đọc qua allowlist
    "human_review",  # cổng HITL: chat không có quyền ghi, mọi yêu cầu ghi bị chặn tại đây
    "assess",        # đếm vòng, kiểm trần chi phí
    "finalize",      # câu trả lời đầy đủ
    "partial",       # trả lời một phần (hết vòng / chạm trần chi phí)
    "refusal",       # từ chối do guardrail chặn input
]

StopReason = Literal["", "max_iterations", "budget", "bad_reply"]


class AgentState(TypedDict, total=False):
    # Qua nhiều lượt (route nạp từ lịch sử chat lưu trong Postgres)
    history: list[dict]  # [{"role": "user" | "assistant", "content": ...}], cắt theo CHAT_HISTORY_TURNS

    # Một câu hỏi
    query: str
    incident_context: str  # G5-22: tóm tắt incident người dùng đang xem (rỗng = chat chung), route điền mỗi lượt
    # G6-17 H: cửa sổ incident (`ChatAnchor.to_state`: incident_id, alert_time, start, end; ISO) để tool telemetry
    # mặc định đọc lúc sự cố thay vì "N phút gần nhất". Rỗng / thiếu = chat chung.
    incident_window: dict
    turn_id: str
    messages: list[dict]  # hội thoại LLM của lượt này (sau system + history + câu hỏi): reply + kết quả tool
    iteration_count: int
    max_iterations: int
    stage: Stage
    last_decision: dict  # {"action": "tool" | "final", "calls": [{"name", "args"}], "answer": str, "thought": str}
    tool_trace: list[dict]  # [{"tool", "args", "ok", "error"}] — đếm bằng code, không do LLM khai
    pending_action: dict | None  # yêu cầu thao tác ghi vừa bị từ chối → human_review ghi nhận
    blocked_actions: list[str]
    cost_usd: float
    llm_calls: int
    stop_reason: StopReason

    # Output
    response: str
    refusal_reason: str
    error: str
