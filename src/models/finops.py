"""FinOps: chi phí LLM theo thời gian, thành phần, model, incident, người dùng (G5-02, PRD E.9, §8.3 `GET /finops/summary`).

Nguồn: sổ `llm_usage` (migration 007), một dòng cho mỗi lượt gọi model thật (chat completion hoặc embedding), ghi
trong `src/services/llm_usage.py`. Số là USD do backend tự tính từ token (`LLM_PRICE_*`), giống số gửi lên Langfuse.

- `component`: `rca` (chẩn đoán incident), `chat` (trợ lý AI), `ingest` (nạp tri thức), `other` (ngoài các luồng
  trên, vd. bench chạy tay).
- `kind`: `llm` (chat completion) hoặc `embedding`.
- "Ngày" tính theo giờ địa phương `utc_offset_hours` (mặc định +7). `by_day` luôn đủ mọi ngày trong khoảng (ngày
  không có lượt gọi = 0) để vẽ biểu đồ.
- Phân vị: nearest-rank. `count = 0` thì mọi số bằng 0.
- `storage="memory"`: backend không có Postgres, số chỉ là của process hiện tại và mất khi restart.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

UsageKind = Literal["llm", "embedding"]
COMPONENTS: tuple[str, ...] = ("rca", "chat", "ingest", "other")
MAX_DAYS = 31


class UsageTotals(BaseModel):
    cost_usd: float = 0.0
    calls: int = 0
    failed_calls: int = Field(default=0, description="Lượt gọi lỗi (timeout, 5xx…): không tốn tiền nhưng cần theo dõi")
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0


class UsageGroup(UsageTotals):
    key: str = Field(..., description="Tên thành phần / model / kind")


class DayUsage(BaseModel):
    date: date
    cost_usd: float = 0.0
    calls: int = 0
    by_component: dict[str, float] = Field(default_factory=dict, description="USD theo thành phần, chỉ thành phần có gọi")


class Distribution(BaseModel):
    count: int = 0
    p50: float = 0.0
    p90: float = 0.0
    max: float = 0.0


class IncidentCost(BaseModel):
    incident_id: str
    cost_usd: float
    calls: int
    runs: int = Field(..., description="Số lần chẩn đoán (chạy lại thủ công tính thêm một lần)")
    last_at: datetime


class UserChatCost(BaseModel):
    username: str
    cost_usd: float
    questions: int
    calls: int


class BudgetStatus(BaseModel):
    daily_budget_usd: float = Field(..., description="LLM_DAILY_BUDGET_USD; 0 = không đặt")
    today_cost_usd: float
    today_ratio: float | None = Field(..., description="today_cost_usd / daily_budget_usd; null khi không đặt ngân sách")
    over_budget: bool


class FinOpsSummary(BaseModel):
    generated_at: datetime
    start: datetime = Field(..., description="Đầu khoảng (0 giờ địa phương của ngày đầu tiên)")
    end: datetime
    days: int
    utc_offset_hours: int
    currency: Literal["USD"] = "USD"
    storage: Literal["postgres", "memory"]
    totals: UsageTotals
    budget: BudgetStatus
    by_day: list[DayUsage]
    by_component: list[UsageGroup]
    by_kind: list[UsageGroup]
    by_model: list[UsageGroup]
    top_incidents: list[IncidentCost] = Field(..., description="Tối đa 10 incident tốn nhất (component rca)")
    chat_by_user: list[UserChatCost]
    per_incident_usd: Distribution = Field(..., description="Chi phí mỗi incident (cộng mọi lần chẩn đoán)")
    per_chat_question_usd: Distribution
    llm_latency_ms: Distribution = Field(..., description="Thời gian mỗi lượt gọi chat completion thành công")
    unrecorded_events: int = Field(0, description="Lượt gọi không ghi được vào sổ từ khi process khởi động")
