"""Quá trình chẩn đoán của một incident (G5-30, PRD E.10): contract của `GET /incidents/{id}/trace`.

Một lần chẩn đoán (`generation`) là danh sách bước phẳng, xếp theo `seq` (thứ tự bắt đầu); cây dựng lại bằng
`parent_seq`. Bước = một span đã có trên Langfuse (cùng tên): `incident`, `diagnose`, `topology`, `ranking`,
`investigate`, `collect`, `rag`, `search_knowledge`, `recall_live_memory`, `iteration-N`, `llm`, `tool:<tên>`,
`checklist`, `grounding`, `propose`. `stage` gom bước theo tầng của pipeline để dashboard vẽ.

`status = "running"`: bước đang chạy (chỉ có trong lúc incident `diagnosing`, lấy từ bộ nhớ của tiến trình chạy
chẩn đoán); các bước đã xong đọc từ sổ `agent_steps` (migration 011) hoặc sổ bộ nhớ khi không có Postgres.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

StepStage = Literal["pipeline", "evidence", "rag", "investigate", "verify", "propose", "other"]
StepStatus = Literal["running", "ok", "warning", "error"]
TraceStatus = Literal["running", "done", "empty"]


class AgentStep(BaseModel):
    seq: int = Field(..., ge=1, description="Thứ tự bắt đầu trong lần chẩn đoán")
    parent_seq: int | None = Field(default=None, description="Bước bao ngoài; null = gốc")
    name: str
    kind: str = Field(..., description="Loại span Langfuse: span | chain | tool | generation | guardrail | retriever | agent")
    stage: StepStage
    status: StepStatus
    status_message: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    input: Any = None
    metadata: dict[str, Any] | None = Field(default=None, description="round, forced, run_index… (như metadata Langfuse)")
    output: Any = Field(default=None, description="Đã redact + cắt ngắn; lời gọi LLM: nội dung trả lời (thought / tool call / kết luận)")
    model: str | None = None
    tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)


class AgentTrace(BaseModel):
    incident_id: str
    generation: int | None = Field(default=None, description="Lần chẩn đoán đang xem; null khi chưa có bước nào")
    generations: list[int] = Field(default_factory=list, description="Mọi lần chẩn đoán có bước, tăng dần")
    status: TraceStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0, description="Tổng chi phí các lời gọi LLM (bước `llm`)")
    embedding_cost_usd: float = Field(
        default=0.0, ge=0.0, description="Chi phí embedding của các lần tra RAG (bước `search_knowledge`, G6-17)"
    )
    budget_usd: float | None = Field(
        default=None, description="Trần chi phí / incident Verifier đã áp (bước `grounding`); null khi chưa tới Verifier"
    )
    tokens: int = Field(default=0, ge=0)
    llm_calls: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    trace_url: str | None = Field(default=None, description="Trace Langfuse của lần chẩn đoán mới nhất (từ rca)")
    storage: Literal["postgres", "memory"] = "memory"
    steps: list[AgentStep] = Field(default_factory=list)
