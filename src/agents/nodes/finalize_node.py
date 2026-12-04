"""Node `finalize` / `finalize_with_partial` — câu trả lời người dùng thấy.

- `finalize`: câu trả lời LLM đưa ra ở `reason` (hoặc lời từ chối của guardrail input).
- `finalize_with_partial`: hết vòng gọi tool → một lời gọi cuối, cấm gọi tool, trả lời bằng dữ kiện đã có (chỉ khi còn
  ngân sách); chạm trần chi phí / model trả sai dạng → không gọi thêm, báo rõ đã đọc được gì.
- Mọi câu trả lời qua `guardrails.check_output_text`: lộ system prompt / key → chặn cả câu; số thẻ, CVV, email, token
  → che (G5-11, lớp thứ hai sau lớp che ở tool). `history` lưu bản đã che. Lượt hỏi / đáp được thêm vào `history` cho
  câu hỏi sau; context tool của lượt bị bỏ.
"""

from __future__ import annotations

import logging
import re

from src.agents.chat_state import AgentState
from src.agents.guardrails import GuardrailViolation, guardrails
from src.agents.nodes.runtime import ChatRuntime, history_messages, parse_reply

logger = logging.getLogger("ai20k.finalize")

FORCE_FINAL = ("Đã hết lượt gọi tool cho câu hỏi này. Trả lời NGAY bằng {\"answer\": \"...\"} từ dữ kiện đã có, "
               "nói rõ phần nào chưa kiểm tra được. Không gọi tool.")
# Ký tự vô hình / điều khiển model đôi khi sinh ở cuối câu (zero-width, BOM, bidi): bỏ trước khi trả người dùng.
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_answer(text: str) -> str:
    return _INVISIBLE.sub("", text).strip()


STOP_NOTE = {
    "max_iterations": "đã dùng hết {n} lượt gọi tool",
    "budget": "đã chạm trần chi phí {budget} USD cho một câu hỏi",
    "bad_reply": "model trả lời sai định dạng",
}


def _tools_used(state: AgentState) -> str:
    names = []
    for t in state.get("tool_trace", []):
        if t["tool"] not in names:
            names.append(t["tool"])
    return ", ".join(f"`{n}`" for n in names) or "chưa có"


def make_finalize_node(rt: ChatRuntime, *, partial: bool):
    async def finalize_node(state: AgentState) -> dict:
        s = rt.settings
        out: dict = {"stage": "partial" if partial else "finalize"}
        if state.get("refusal_reason"):
            answer = f"Tôi không thể xử lý yêu cầu này: {state['refusal_reason']}"
            out["stage"] = "refusal"
        elif not partial:
            answer = state.get("last_decision", {}).get("answer", "")
        else:
            reason = state.get("stop_reason") or "max_iterations"
            answer = ""
            if reason == "max_iterations" and state.get("cost_usd", 0.0) < s.chat_budget_usd:
                messages = [
                    {"role": "system", "content": rt.system_prompt(state.get("max_iterations", 0))},
                    *history_messages(state.get("history", []), s.chat_history_turns),
                    {"role": "user", "content": state.get("query", "")},
                    *state.get("messages", []),
                    {"role": "user", "content": FORCE_FINAL},
                ]
                reply = await rt.chat()(messages)
                out["cost_usd"] = state.get("cost_usd", 0.0) + reply.cost_usd
                out["llm_calls"] = state.get("llm_calls", 0) + 1
                decision = parse_reply(reply.content)
                answer = decision["answer"] if decision["action"] == "final" else ""
            note = STOP_NOTE.get(reason, reason).format(n=state.get("max_iterations", 0), budget=s.chat_budget_usd)
            if not answer:
                answer = f"Chưa trả lời được trọn vẹn ({note}). Tool đã đọc: {_tools_used(state)}. Hãy hỏi hẹp hơn " \
                         "(một service, một khung giờ) hoặc xem trực tiếp trên dashboard."
            else:
                answer += f"\n\n_[Trả lời một phần: {note}.]_"
        answer = clean_answer(answer)
        try:
            answer = guardrails.check_output_text(answer)  # che thẻ / CVV / email / token còn sót (G5-11)
        except GuardrailViolation as exc:
            logger.error("chat finalize — câu trả lời bị chặn: %s", exc.detail)
            answer = "Câu trả lời bị chặn vì có thể lộ thông tin nội bộ. Hãy hỏi lại theo cách khác."
        history = [*state.get("history", []), {"role": "user", "content": state.get("query", "")},
                   {"role": "assistant", "content": answer}]
        rt.drop(state.get("turn_id", ""))
        out |= {"response": answer, "history": history_messages(history, max(s.chat_history_turns, 1))}
        return out

    return finalize_node
