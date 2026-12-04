"""Agent chat CHỈ ĐỌC (G5-06, PRD E.8): trang "Trợ lý AI" của dashboard, `POST /api/v1/chat`.

Vòng ReAct có giới hạn trên `gpt-6-luna` (giao thức JSON `{"tool_calls": [...]}` như investigator, vì luna từ chối
native tool calling khi bật reasoning), prompt ở `prompts/chat_agent.md`, tool ở `src/agents/tools/chat_tools.py`.

    entry → guardrail_check ─┬─ (bị chặn) ────────────────────────────────▶ finalize ─▶ END
                             └─▶ reason ─┬─ final ─────────────────────────▶ finalize
                                         ├─ stop (trần chi phí / sai dạng) ▶ finalize_with_partial ─▶ END
                                         └─ tool ─▶ act ─┬─ (đòi thao tác ghi) ─▶ human_review ─┐
                                                         └──────────────────────────────────────┴─▶ assess
                                 assess ─┬─ chạm trần chi phí / hết vòng ─▶ finalize_with_partial
                                         └─ còn lại ─▶ reason

- Chỉ đọc: tool ghi không tồn tại; tên trông như thao tác ghi bị allowlist từ chối, `human_review` ghi nhận lần bị
  chặn (không có interrupt / resume: chat không duyệt được gì). Thay đổi hệ thống chỉ qua `src/hitl/`.
- Mỗi câu hỏi: tối đa `AGENT_MAX_ITERATIONS` vòng tool, trần `CHAT_BUDGET_USD` (kiểm trước mỗi lời gọi LLM), timeout
  ở route. Checkpointer `BoundedMemorySaver` (chat_memory.py: tối đa `CHAT_MAX_SESSIONS` session, TTL
  `CHAT_SESSION_TTL_MINUTES`) theo `thread_id` = `session_id` giữ `history` cho câu hỏi tiếp theo.

`build_graph()` nhận `chat_fn` / `context_factory` để test chạy bằng LLM giả + datasource giả.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import uuid4

from langgraph.graph import END, StateGraph

from src.agents.chat_memory import BoundedMemorySaver
from src.agents.chat_state import AgentState
from src.agents.guardrails import GuardrailViolation, guardrails
from src.agents.llm_client import ChatFn
from src.agents.nodes.act_node import make_act_node
from src.agents.nodes.assess_node import make_assess_node
from src.agents.nodes.finalize_node import make_finalize_node
from src.agents.nodes.human_review_node import human_review_node
from src.agents.nodes.reason_node import make_reason_node
from src.agents.nodes.runtime import ChatRuntime
from src.agents.tools.chat_tools import ChatContext
from src.config import Settings, get_settings

logger = logging.getLogger("ai20k.graph")

__all__ = ["build_graph", "agent"]


async def guardrail_check_node(state: AgentState) -> dict:
    """Chặn prompt injection lộ liễu TRƯỚC khi câu hỏi tới LLM."""
    try:
        guardrails.check_input(state.get("query", ""))
    except GuardrailViolation as exc:
        return {"refusal_reason": exc.detail, "stage": "refusal"}
    return {"stage": "guardrail"}


def make_entry_node(rt: ChatRuntime):
    """Đặt lại trường của MỘT câu hỏi (checkpointer giữ state theo thread); `history` giữ nguyên."""

    async def entry_node(state: AgentState) -> dict:
        return {
            "turn_id": uuid4().hex,
            "max_iterations": rt.max_iterations or rt.settings.agent_max_iterations,
            "iteration_count": 0,
            "messages": [],
            "last_decision": {},
            "tool_trace": [],
            "pending_action": None,
            "blocked_actions": [],
            "cost_usd": 0.0,
            "llm_calls": 0,
            "stop_reason": "",
            "refusal_reason": "",
            "response": "",
            "history": state.get("history", []),
        }

    return entry_node


# ---------------- router ----------------
def route_after_guardrail(state: AgentState) -> str:
    return "finalize" if state.get("refusal_reason") else "reason"


def route_after_reason(state: AgentState) -> str:
    action = state.get("last_decision", {}).get("action")
    if action == "tool":
        return "act"
    if action == "final":
        return "finalize"
    return "finalize_with_partial"  # stop (trần chi phí) / bad_reply


def route_after_act(state: AgentState) -> str:
    return "human_review" if state.get("pending_action") else "assess"


def route_after_assess(state: AgentState) -> str:
    return "finalize_with_partial" if state.get("stop_reason") else "reason"


def build_graph(
    *,
    chat_fn: ChatFn | None = None,
    context_factory: Callable[[], ChatContext] | None = None,
    settings_fn: Callable[[], Settings] = get_settings,
    max_iterations: int | None = None,
    checkpointer=None,
):
    rt = ChatRuntime(chat_fn=chat_fn, context_factory=context_factory, settings_fn=settings_fn,
                     max_iterations=max_iterations)
    graph = StateGraph(AgentState)
    graph.add_node("entry", make_entry_node(rt))
    graph.add_node("guardrail_check", guardrail_check_node)
    graph.add_node("reason", make_reason_node(rt))
    graph.add_node("act", make_act_node(rt))
    graph.add_node("human_review", human_review_node)
    graph.add_node("assess", make_assess_node(rt))
    graph.add_node("finalize", make_finalize_node(rt, partial=False))
    graph.add_node("finalize_with_partial", make_finalize_node(rt, partial=True))

    graph.set_entry_point("entry")
    graph.add_edge("entry", "guardrail_check")
    graph.add_conditional_edges("guardrail_check", route_after_guardrail, ["reason", "finalize"])
    graph.add_conditional_edges("reason", route_after_reason, ["act", "finalize", "finalize_with_partial"])
    graph.add_conditional_edges("act", route_after_act, ["human_review", "assess"])
    graph.add_edge("human_review", "assess")
    graph.add_conditional_edges("assess", route_after_assess, ["reason", "finalize_with_partial"])
    graph.add_edge("finalize", END)
    graph.add_edge("finalize_with_partial", END)
    return graph.compile(checkpointer=checkpointer if checkpointer is not None else BoundedMemorySaver.from_settings())


agent = build_graph()
