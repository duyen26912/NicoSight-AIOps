"""Agent chat chỉ đọc (G5-06, PRD E.8; trang "Trợ lý AI" của dashboard): `POST /chat`, `GET /status`.

Graph ở `src/agents/chat_graph.py` (checkpointer MemorySaver, `thread_id` = `session_id`: gửi lại để giữ ngữ cảnh).
Cần đăng nhập (SRE hoặc Team Lead). Chat chỉ đọc nên không có endpoint duyệt / resume (đã bỏ `POST /chat/resume`
của template ở G5-06): thay đổi hệ thống chỉ qua đề xuất + HITL (`src/hitl/`). Mỗi câu hỏi tối đa `CHAT_TIMEOUT_S`
giây; quá giờ trả lời một phần (200), không treo request. Pipeline chẩn đoán không đi qua đây.
"""

import asyncio
import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException

from src.agents.chat_graph import agent
from src.api.deps import current_user
from src.config import get_settings
from src.models.auth import User
from src.models.schemas import ChatRequest, ChatResponse, ChatToolCall
from src.services import llm_usage, tracing

logger = logging.getLogger("ai20k.api")

router = APIRouter()

TIMEOUT_ANSWER = ("Chưa trả lời kịp trong {s:.0f} giây (telemetry hoặc model phản hồi chậm). Hãy hỏi hẹp hơn (một "
                  "service, một khung giờ) hoặc thử lại sau.")


def _config(session_id: str) -> dict:
    return {"configurable": {"thread_id": session_id}}


def to_chat_response(result: dict, session_id: str) -> ChatResponse:
    trace = result.get("tool_trace", [])
    calls = [ChatToolCall(name=t["tool"] or "?", args=t.get("args") or {}, ok=t.get("ok", False), error=t.get("error"))
             for t in trace]
    analysis = ", ".join(f"{c.name}{'' if c.ok else f' ({c.error})'}" for c in calls)
    return ChatResponse(
        response=result.get("response", ""),
        analysis=analysis,
        session_id=session_id,
        tool_calls=calls,
        partial=result.get("stage") == "partial",
        cost_usd=round(result.get("cost_usd", 0.0), 6),
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, user: User = Depends(current_user)) -> ChatResponse:
    """Hỏi trợ lý AI (chỉ đọc). Gửi lại `session_id` của câu trả lời trước để giữ ngữ cảnh hội thoại."""
    timeout = get_settings().chat_timeout_s
    # Sổ chi phí (G5-02): mọi lượt gọi model của câu hỏi này ghi component chat + session + người hỏi.
    scope = llm_usage.usage_scope("chat", session_id=request.session_id, request_id=uuid4().hex,
                                  username=user.username)
    with scope, tracing.diagnosis_trace(request.session_id, mode="chat", name="chat", as_type="agent",
                                 metadata={"user": user.username, "role": user.role},
                                 input=request.message) as obs:
        try:
            result = await asyncio.wait_for(
                agent.ainvoke({"query": request.message}, config=_config(request.session_id)), timeout=timeout
            )
        except TimeoutError:
            logger.warning("chat timeout %.0fs session=%s", timeout, request.session_id)
            obs.update(level="WARNING", status_message="timeout")
            return ChatResponse(response=TIMEOUT_ANSWER.format(s=timeout), analysis="", session_id=request.session_id,
                                partial=True)
        except Exception as exc:
            logger.error("FAILED /chat — %s", exc)
            raise HTTPException(status_code=500, detail="Trợ lý AI gặp lỗi, thử lại sau") from exc
        out = to_chat_response(result, request.session_id)
        obs.update(output=out.response, metadata={"tools": [c.name for c in out.tool_calls], "cost_usd": out.cost_usd,
                                                  "partial": out.partial})
    return out


@router.get("/status")
async def agent_status():
    """Kiểm tra trạng thái agent."""
    return {"status": "ready", "agent": "chat chỉ đọc (G5-06)"}
