"""Pydantic schemas — schema-first anti-hallucination (good practice #4, team 012).

Vì sao tồn tại: output LLM không validate = không biết lúc nào agent bịa.
Mọi output quan trọng (quyết định reasoning, câu trả lời cuối) PHẢI đi qua
một Pydantic schema ở đây; sai schema → exception tường minh, không có
silent fallback.
"""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChatIncidentRef(BaseModel):
    """Ngữ cảnh chat (G5-22): người dùng đang ở trang incident này; backend nạp sẵn tóm tắt incident vào prompt."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str = Field(..., pattern=r"^inc-[a-z0-9]{1,40}$")


# G6-12: id cuộc chat = uuid4().hex, khớp CHECK của bảng chat_sessions (migration 013).
CHAT_SESSION_ID_PATTERN = r"^[a-f0-9]{32}$"


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000, description="Tin nhắn từ user")
    session_id: str = Field(
        default_factory=lambda: uuid4().hex,
        pattern=CHAT_SESSION_ID_PATTERN,
        description="Id cuộc chat (32 ký tự hex). Gửi lại để hỏi tiếp cuộc cũ (backend đọc lịch sử trong Postgres); "
                    "bỏ trống → cuộc mới. Cuộc của người khác / đã xoá → 404 (G6-12)",
    )
    context: ChatIncidentRef | None = Field(
        default=None, description="Chat cạnh trang incident (G5-22): incident không tồn tại → 404 trước khi stream")


class ChatToolCall(BaseModel):
    """Một lần agent chat gọi tool chỉ đọc (G5-06), đếm bằng code."""

    name: str
    args: dict = Field(default_factory=dict)
    ok: bool
    error: str | None = Field(default=None, description="unknown_tool | write_forbidden | bad_args | source_error")
    output: str = Field(default="", description="Kết quả tool (đã che dữ liệu nhạy cảm, cắt ≤ 4.000 ký tự; G5-36)")


class ChatResponse(BaseModel):
    response: str = Field(..., description="Câu trả lời (Markdown; dashboard render không cho HTML thô)")
    analysis: str = Field(default="", description="Tóm tắt một dòng các tool đã gọi")
    session_id: str = Field(default="", description="Thread ID để gửi lại ở câu hỏi tiếp theo (giữ ngữ cảnh)")
    tool_calls: list[ChatToolCall] = Field(default_factory=list, description="Tool đã gọi, theo thứ tự (G5-06)")
    partial: bool = Field(default=False, description="Trả lời một phần: hết vòng tool / chạm trần chi phí / timeout")
    cost_usd: float = Field(default=0.0, ge=0, description="Chi phí LLM của câu hỏi này")


# ---- SSE của POST /chat/stream (G5-17). Mỗi event: `event: <tên>` + `data: <JSON>`; dòng `: ping` là heartbeat. ----
ChatStage = Literal["guardrail", "reason", "act", "finalize"]


class ChatStreamStart(BaseModel):
    """`start`: event đầu tiên, trả `session_id` ngay (client không gửi thì server sinh)."""

    session_id: str


class ChatStreamStatus(BaseModel):
    """`status`: agent BẮT ĐẦU một chặng. `act` kèm tên tool sắp chạy (kết quả tới sau bằng `tool_call`)."""

    stage: ChatStage
    iteration: int = Field(..., ge=1, description="Vòng ReAct hiện tại (1 = vòng đầu)")
    tools: list[str] = Field(default_factory=list, description="Chỉ ở stage=act: tool sắp chạy, theo thứ tự")


class ChatStreamError(BaseModel):
    """`error`: lỗi giữa chừng (stream đã mở nên không đổi được HTTP status); cùng dạng `error` của PRD §8.3."""

    code: str
    message: str

# `tool_call`: một `ChatToolCall` ngay khi tool chạy xong. `final`: `ChatResponse` đầy đủ như POST /chat, event cuối.


# ---- Lịch sử chat lâu dài (G6-12): GET / DELETE /chat/sessions, chỉ cuộc của chính người gọi. ----
class ChatSessionSummary(BaseModel):
    """Một cuộc chat trong danh sách (`GET /chat/sessions`), mới cập nhật nhất trước."""

    id: str
    title: str = Field(..., description="Câu hỏi đầu, cắt 60 ký tự")
    incident_id: str | None = Field(default=None, description="Incident của câu hỏi đầu (chat cạnh trang incident)")
    created_at: datetime
    updated_at: datetime
    turns: int = Field(..., ge=0, description="Số lượt hỏi / đáp")


class ChatTurn(BaseModel):
    """Một lượt hỏi / đáp đã lưu. `answer` là bản đã qua guardrail output (đã che)."""

    seq: int = Field(..., ge=1)
    question: str
    answer: str
    tool_calls: list[ChatToolCall] = Field(default_factory=list)
    partial: bool = False
    cost_usd: float = Field(default=0.0, ge=0)
    at: datetime


class ChatSessionDetail(BaseModel):
    """`GET /chat/sessions/{id}`: cuộc chat + các lượt theo thứ tự."""

    session: ChatSessionSummary
    turns: list[ChatTurn] = Field(default_factory=list)


class AgentDecision(BaseModel):
    """Output của node `reason` — LLM PHẢI trả đúng schema này.

    model_validator enforce nhất quán nội tại (action=tool thì phải có
    tool_name) — bắt lỗi schema ở chỗ sinh ra, không đợi chạy sai ở runtime.
    """

    thought: str = Field(..., min_length=1, description="Suy luận ngắn của agent ở vòng này")
    action: Literal["tool", "final"]
    tool_name: str | None = Field(default=None, description="Bắt buộc nếu action='tool'")
    tool_args: dict = Field(default_factory=dict, description="Tham số cho tool")
    enough_data: bool = Field(
        default=False,
        description="Self-assessment: đã đủ dữ kiện để trả lời chưa?",
    )
    final_answer: str | None = Field(default=None, description="Bắt buộc nếu action='final'")

    @model_validator(mode="after")
    def _check_consistency(self) -> "AgentDecision":
        if self.action == "tool" and not self.tool_name:
            raise ValueError("action='tool' đòi hỏi tool_name không rỗng")
        if self.action == "final":
            if self.tool_name:
                raise ValueError("action='final' không được kèm tool_name")
            if not self.final_answer or not self.final_answer.strip():
                raise ValueError("action='final' đòi hỏi final_answer không rỗng")
        return self


class FinalAnswer(BaseModel):
    """Output của node `finalize` / `finalize_with_partial`."""

    answer: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    used_tools: list[str] = Field(default_factory=list)

