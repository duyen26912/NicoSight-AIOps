"""Agent chat chỉ đọc (G5-06, PRD E.8; trang "Trợ lý AI" của dashboard): `POST /chat`, `POST /chat/stream`,
`GET /status`.

Graph ở `src/agents/chat_graph.py` (checkpointer BoundedMemorySaver: giới hạn số session + TTL, `thread_id` =
`session_id`: gửi lại để giữ ngữ cảnh).
Cần đăng nhập (SRE hoặc Team Lead). Chat chỉ đọc nên không có endpoint duyệt / resume (đã bỏ `POST /chat/resume`
của template ở G5-06): thay đổi hệ thống chỉ qua đề xuất + HITL (`src/hitl/`). Mỗi câu hỏi tối đa `CHAT_TIMEOUT_S`
giây; quá giờ trả lời một phần (kèm các tool đã chạy xong), không treo request. Pipeline chẩn đoán không đi qua đây.

Streaming (G5-17): `POST /chat/stream` trả `text/event-stream` (SSE) theo tiến trình graph — `start`, `status` (bắt đầu
một chặng), `tool_call` (mỗi tool ngay khi chạy xong), `final` (= body của `POST /chat`) hoặc `error`; dòng `: ping`
mỗi `HEARTBEAT_S` giây khi model chậm. Hai route dùng chung `chat_events()`: graph chạy trong task riêng, đẩy chunk
vào hàng đợi; bên đọc giữ hạn chót. Client ngắt kết nối → huỷ task graph (không gọi model tiếp). Lỗi trước khi stream
mở (401, 422, 404 incident, 429 rate limit) vẫn trả HTTP status thường.

Chat cạnh trang incident (G5-22): `context.incident_id` → route kiểm incident có thật (404 trước khi stream), đọc tóm
tắt incident bằng chính tool `get_incident` (code, không LLM) và đặt vào state `incident_context` mỗi lượt; prompt
đưa nó vào khối `{{incident_context}}` (dữ liệu, không phải chỉ thị). Không có `context` → khối rỗng (kể cả khi cùng
`session_id` trước đó có context).

Rate limit (G5-11): mỗi người tối đa `CHAT_RATE_PER_MIN` câu hỏi / 60 giây, chung cho hai route; vượt → 429
`RATE_LIMITED` + `Retry-After` (`src/api/rate_limit.py`), kiểm trước mọi việc khác của route (kể cả tra incident).
Trần chi phí theo ngày (G5-15): mỗi người tối đa `CHAT_DAILY_BUDGET_USD` chi phí chat mỗi ngày (đọc sổ `llm_usage`);
hết trần → 429 `RATE_LIMITED` tới 0 giờ hôm sau (`src/api/chat_budget.py`), kiểm ngay sau rate limit.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.agents.chat_graph import agent
from src.agents.nodes.runtime import MAX_CALLS_PER_ROUND
from src.api.chat_budget import enforce_chat_daily_budget
from src.api.deps import current_user
from src.api.errors import ApiError, error_responses
from src.api.rate_limit import enforce_chat_rate
from src.config import get_settings
from src.models.auth import User
from src.models.schemas import (
    ChatRequest,
    ChatResponse,
    ChatStreamError,
    ChatStreamStart,
    ChatStreamStatus,
    ChatToolCall,
)
from src.services import llm_usage, tracing

logger = logging.getLogger("ai20k.api")

router = APIRouter()

TIMEOUT_ANSWER = ("Chưa trả lời kịp trong {s:.0f} giây (telemetry hoặc model phản hồi chậm). Hãy hỏi hẹp hơn (một "
                  "service, một khung giờ) hoặc thử lại sau.")
ERROR_MESSAGE = "Trợ lý AI gặp lỗi, thử lại sau"
HEARTBEAT_S = 15.0  # dòng `: ping` khi chưa có event: proxy không cắt kết nối im lặng (nginx read timeout 60–120 s)

# Node của graph → chặng báo cho client. `entry`, `assess`, `human_review` là nội bộ / tức thì nên không báo.
STATUS_STAGES = {
    "guardrail_check": "guardrail",
    "reason": "reason",
    "act": "act",
    "finalize": "finalize",
    "finalize_with_partial": "finalize",
}


def _config(session_id: str) -> dict:
    return {"configurable": {"thread_id": session_id}}


def _tool_call(t: dict) -> ChatToolCall:
    return ChatToolCall(name=t["tool"] or "?", args=t.get("args") or {}, ok=t.get("ok", False), error=t.get("error"),
                        output=t.get("output") or "")


def to_chat_response(result: dict, session_id: str) -> ChatResponse:
    calls = [_tool_call(t) for t in result.get("tool_trace", [])]
    analysis = ", ".join(f"{c.name}{'' if c.ok else f' ({c.error})'}" for c in calls)
    return ChatResponse(
        response=result.get("response", ""),
        analysis=analysis,
        session_id=session_id,
        tool_calls=calls,
        partial=result.get("stage") == "partial",
        cost_usd=round(result.get("cost_usd", 0.0), 6),
    )


def _merge(state: dict, chunk: dict) -> None:
    """Gộp một chunk `updates` ({node: giá trị trả về}) vào state đang dựng (AgentState không có reducer)."""
    for values in chunk.values():
        if isinstance(values, dict):
            state.update(values)


@dataclass(frozen=True)
class ChatEvent:
    """Một event của câu hỏi. `ping`: không có data (heartbeat)."""

    name: str  # start | status | tool_call | final | error | ping
    data: BaseModel | None = None


def incident_summary(incident_id: str) -> str:
    """Tóm tắt incident cho prompt (G5-22) = kết quả tool `get_incident`. Không có incident → ApiError 404."""
    from src.agents.tools.chat_aiops import _get_incident
    from src.agents.tools.chat_tools import ChatContext
    from src.agents.tools.observability import ToolArgError

    try:
        return _get_incident(ChatContext(), incident_id)
    except ToolArgError as e:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại") from e


async def chat_events(request: ChatRequest, user: User, *, heartbeat_s: float = HEARTBEAT_S,
                      incident_context: str = "") -> AsyncIterator[ChatEvent]:
    """Chạy một câu hỏi, phát event theo tiến trình; luôn kết thúc bằng `final` hoặc `error`."""
    session_id = request.session_id
    timeout = get_settings().chat_timeout_s
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
    stop = {"reason": ""}  # bên đọc đặt "timeout" / "disconnect" trước khi huỷ task graph

    async def produce() -> None:
        # Sổ chi phí (G5-02) + trace Langfuse mở TRONG task graph: contextvar theo task, bao trọn mọi lượt gọi model.
        scope = llm_usage.usage_scope("chat", session_id=session_id, request_id=uuid4().hex, username=user.username)
        seen: dict = {}
        with scope, tracing.diagnosis_trace(session_id, mode="chat", name="chat", as_type="agent",
                                            metadata={"user": user.username, "role": user.role},
                                            input=request.message) as obs:
            try:
                async for mode, chunk in agent.astream({"query": request.message, "incident_context": incident_context},
                                                       config=_config(session_id),
                                                       stream_mode=["tasks", "updates"]):
                    if mode == "updates":
                        _merge(seen, chunk)
                    await queue.put((mode, chunk))
            except asyncio.CancelledError:
                obs.update(level="WARNING", status_message=stop["reason"] or "cancelled",
                           metadata={"tools": [t["tool"] for t in seen.get("tool_trace", [])]})
                raise
            except Exception as exc:
                logger.error("FAILED /chat — %s", exc)
                obs.update(level="ERROR", status_message=str(exc)[:200])
                await queue.put(("error", exc))
                return
            out = to_chat_response(seen, session_id)
            obs.update(output=out.response, metadata={"tools": [c.name for c in out.tool_calls],
                                                      "cost_usd": out.cost_usd, "partial": out.partial})
        await queue.put(("done", None))

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    state: dict = {}  # state dựng theo thứ tự event bên đọc đã phát
    sent = 0  # số phần tử tool_trace đã phát thành `tool_call`
    task = asyncio.create_task(produce())
    try:
        yield ChatEvent("start", ChatStreamStart(session_id=session_id))
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                kind, chunk = await asyncio.wait_for(queue.get(), min(remaining, heartbeat_s))
            except TimeoutError:
                if loop.time() < deadline:
                    yield ChatEvent("ping")
                continue
            if kind == "done":
                yield ChatEvent("final", to_chat_response(state, session_id))
                return
            if kind == "error":
                yield ChatEvent("error", ChatStreamError(code="INTERNAL_ERROR", message=ERROR_MESSAGE))
                return
            if kind == "tasks":
                stage = STATUS_STAGES.get(chunk.get("name", ""))
                if stage and "result" not in chunk:  # task bắt đầu (task xong có khoá `result`)
                    tools = ([c.get("name") or "?" for c in state.get("last_decision", {}).get("calls", [])]
                             [:MAX_CALLS_PER_ROUND] if stage == "act" else [])
                    yield ChatEvent("status", ChatStreamStatus(stage=stage, iteration=state.get("iteration_count", 0)
                                                               + 1, tools=tools))
                continue
            _merge(state, chunk)
            trace = state.get("tool_trace", [])
            for t in trace[sent:]:
                yield ChatEvent("tool_call", _tool_call(t))
            sent = len(trace)
        # Hết giờ: huỷ graph, trả lời một phần kèm các tool đã chạy xong và chi phí đã tốn.
        logger.warning("chat timeout %.0fs session=%s", timeout, session_id)
        stop["reason"] = "timeout"
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        partial = to_chat_response(state, session_id).model_copy(
            update={"response": TIMEOUT_ANSWER.format(s=timeout), "partial": True})
        yield ChatEvent("final", partial)
    finally:
        if not task.done():  # client ngắt kết nối giữa chừng (hoặc bên gọi bỏ dở): không chạy tiếp tốn tiền
            stop["reason"] = stop["reason"] or "client_disconnected"
            logger.info("chat huỷ graph (%s) session=%s", stop["reason"], session_id)
            task.cancel()


def sse(event: ChatEvent) -> str:
    if event.data is None:
        return ": ping\n\n"
    data = json.dumps(event.data.model_dump(mode="json"), ensure_ascii=False)
    return f"event: {event.name}\ndata: {data}\n\n"


async def _incident_context(request: ChatRequest) -> str:
    return await run_in_threadpool(incident_summary, request.context.incident_id) if request.context else ""


async def _check_quota(user: User) -> None:
    """Rate limit theo phút (G5-11, bộ nhớ) rồi trần chi phí theo ngày (G5-15, đọc sổ `llm_usage` trong thread)."""
    try:
        enforce_chat_rate(user.username, get_settings().chat_rate_per_min)
    except ApiError:
        logger.warning("chat rate limit: %s vượt %d câu / phút", user.username, get_settings().chat_rate_per_min)
        raise
    await run_in_threadpool(enforce_chat_daily_budget, user.username)


@router.post("/chat", response_model=ChatResponse, responses=error_responses(401, 404, 429))
async def chat(request: ChatRequest, user: User = Depends(current_user)) -> ChatResponse:
    """Hỏi trợ lý AI (chỉ đọc), trả một lần. Gửi lại `session_id` của câu trả lời trước để giữ ngữ cảnh hội thoại.
    Quá `CHAT_RATE_PER_MIN` câu / phút (G5-11) hoặc hết `CHAT_DAILY_BUDGET_USD` hôm nay (G5-15) → 429 RATE_LIMITED."""
    await _check_quota(user)
    summary = await _incident_context(request)
    async with contextlib.aclosing(chat_events(request, user, incident_context=summary)) as events:
        async for event in events:
            if event.name == "final":
                return event.data
            if event.name == "error":
                raise HTTPException(status_code=500, detail=ERROR_MESSAGE)
    raise HTTPException(status_code=500, detail=ERROR_MESSAGE)  # không tới được: chat_events luôn có final / error


@router.post(
    "/chat/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}},
                     "description": "SSE: start → (status | tool_call | `: ping`)* → final | error"},
               **error_responses(401, 404, 429)},
)
async def chat_stream(request: ChatRequest, user: User = Depends(current_user)) -> StreamingResponse:
    """Hỏi trợ lý AI (chỉ đọc), stream tiến trình qua SSE (G5-17). `final` có cùng nội dung với body của POST /chat.
    `context.incident_id` (G5-22): chat cạnh trang incident; incident không tồn tại → 404 trước khi mở stream.
    Quá `CHAT_RATE_PER_MIN` câu / phút (G5-11) hoặc hết `CHAT_DAILY_BUDGET_USD` hôm nay (G5-15) → 429 RATE_LIMITED
    trước khi mở stream."""
    await _check_quota(user)
    summary = await _incident_context(request)

    async def body() -> AsyncIterator[str]:
        async with contextlib.aclosing(chat_events(request, user, incident_context=summary)) as events:
            async for event in events:
                yield sse(event)

    # no-transform: middleware nén (Next.js rewrite) không gom stream; X-Accel-Buffering: nginx không buffer.
    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    return StreamingResponse(body(), media_type="text/event-stream", headers=headers)


@router.get("/status")
async def agent_status():
    """Trạng thái agent + stack AI đang chạy (G5-36: trang Cài đặt hiện LangGraph, model LLM, model embedding).

    `llm_configured` = có OPENAI_API_KEY: không có thì agent chạy stub (mock) và RAG tìm theo từ khoá, không gọi model.
    Không trả key, base URL hay cấu hình nhạy cảm.
    """
    from importlib.metadata import PackageNotFoundError, version

    from src.agents.llm_client import llm_configured
    from src.config import get_settings

    s = get_settings()
    try:
        langgraph = version("langgraph")
    except PackageNotFoundError:  # pragma: no cover - langgraph là dependency bắt buộc
        langgraph = None
    provider = "openai-compatible" if s.llm_base_url else "openai"
    return {
        "status": "ready",
        "agent": "chat chỉ đọc (G5-06), stream SSE (G5-17)",
        "langgraph_version": langgraph,
        "llm_provider": provider,
        "llm_model": s.model_rca,
        "embedding_provider": provider,
        "embedding_model": s.model_embedding,
        "llm_configured": llm_configured(s),
    }
