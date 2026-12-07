"""Node `reason` — LLM (gpt-6-luna, giao thức JSON) quyết định vòng này gọi tool chỉ đọc nào hay đã trả lời được.

Trần chi phí kiểm TRƯỚC mỗi lời gọi: đã chạm `CHAT_BUDGET_USD` thì không gọi nữa, chuyển sang trả lời một phần. Chi phí
cộng từ `LLMReply.cost_usd` (backend tự tính theo usage), không do LLM khai.
"""

from __future__ import annotations

import logging

from src.agents.chat_state import AgentState
from src.agents.nodes.runtime import ChatRuntime, history_messages, parse_reply
from src.agents.tools.chat_tools import ChatAnchor

logger = logging.getLogger("ai20k.reason")


def make_reason_node(rt: ChatRuntime):
    async def reason_node(state: AgentState) -> dict:
        s = rt.settings
        cost = state.get("cost_usd", 0.0)
        if cost >= s.chat_budget_usd:
            return {"last_decision": {"action": "stop"}, "stop_reason": "budget", "stage": "reason"}
        messages = [
            {"role": "system", "content": rt.system_prompt(state.get("max_iterations", s.agent_max_iterations),
                                                         state.get("incident_context", ""),
                                                         ChatAnchor.from_state(state.get("incident_window")))},
            *history_messages(state.get("history", []), s.chat_history_turns),
            {"role": "user", "content": state.get("query", "")},
            *state.get("messages", []),
        ]
        reply = await rt.chat()(messages)
        decision = parse_reply(reply.content)
        logger.info("chat reason iter=%d action=%s calls=%s cost=%.4f", state.get("iteration_count", 0),
                    decision["action"], [c["name"] for c in decision["calls"]], cost + reply.cost_usd)
        out = {
            "last_decision": decision,
            "messages": [*state.get("messages", []), {"role": "assistant", "content": reply.content}],
            "cost_usd": cost + reply.cost_usd,
            "llm_calls": state.get("llm_calls", 0) + 1,
            "stage": "reason",
        }
        if decision["action"] == "bad_reply":
            out["stop_reason"] = "bad_reply"
        return out

    return reason_node
