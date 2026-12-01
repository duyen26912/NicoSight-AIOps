"""State của graph chẩn đoán (LangGraph, `src/agents/graph.py`).

Mỗi lần `diagnose()` chạy graph một lần với state mới; không checkpointer (state giữ object Python như `DataSource`,
`ServiceGraph`, `EvidenceLedger`, không serialize). Node chỉ trả về các key nó tạo ra; node nào kết thúc sớm (lỗi,
timeout, không có nghi phạm) thì đặt `result`, router thấy `result` là đi thẳng tới END.

Agent chat của template (`/api/v1/chat`) dùng `AgentState` riêng ở `chat_state.py`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

# Import thật (không TYPE_CHECKING): LangGraph đọc type hint của state lúc build graph.
from src.agents.diagnose import DiagnoseConfig, InvestigationContext, Investigator
from src.datasources.base import DataSource, TimeWindow
from src.evidence.grounding import GroundingReport
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import ServiceGraph
from src.models.incident import Alert
from src.models.rca import DiagnoseMode, RCAResult, RunResult, Suspect


class DiagnosisState(TypedDict, total=False):
    """Mọi node đọc / ghi vào đây. `total=False`: key xuất hiện dần theo bước."""

    # ---- Input (diagnose() đặt một lần) ----
    ds: DataSource
    incident_id: str
    mode: DiagnoseMode
    window: TimeWindow
    alerts: list[Alert]
    config: DiagnoseConfig
    investigator: Investigator | None  # None = chọn theo config (stub / single / react)
    knowledge: Any  # KnowledgeStore | None; để Any để không kéo psycopg (services/vector_store.py) khi import
    started_at: datetime
    t0: float  # time.monotonic() lúc bắt đầu, tính elapsed_s

    # ---- Evidence & Statistical Layer (code, không LLM) ----
    graph: ServiceGraph
    top5: list[Suspect]
    ledger: EvidenceLedger

    # ---- Điều tra (LLM, chỉ đọc) ----
    ctx: InvestigationContext
    investigator_used: Investigator
    run: RunResult

    # ---- Verifier (code) ----
    report: GroundingReport
    confidence: str
    uncertain_reason: str | None
    citations: list[Any]
    evidence: list[Any]

    # ---- Output ----
    result: RCAResult
