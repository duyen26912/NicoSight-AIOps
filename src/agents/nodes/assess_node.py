"""Node `assess` — đếm vòng gọi tool và kiểm trần chi phí; đường DUY NHẤT quay lại `reason`.

  chạm trần chi phí              -> finalize_with_partial (stop_reason=budget)
  iteration >= max_iterations    -> finalize_with_partial (stop_reason=max_iterations)
  còn lại                        -> reason (vòng tiếp)
"""

from __future__ import annotations

import logging

from src.agents.chat_state import AgentState
from src.agents.nodes.runtime import ChatRuntime

logger = logging.getLogger("ai20k.assess")


def make_assess_node(rt: ChatRuntime):
    async def assess_node(state: AgentState) -> dict:
        count = state.get("iteration_count", 0) + 1
        max_iter = state.get("max_iterations", rt.settings.agent_max_iterations)
        out: dict = {"iteration_count": count, "stage": "assess"}
        if state.get("cost_usd", 0.0) >= rt.settings.chat_budget_usd:
            out["stop_reason"] = "budget"
        elif count >= max_iter:
            out["stop_reason"] = "max_iterations"
        logger.info("chat assess vòng %d/%d cost=%.4f stop=%s", count, max_iter, state.get("cost_usd", 0.0),
                    out.get("stop_reason", ""))
        return out

    return assess_node
