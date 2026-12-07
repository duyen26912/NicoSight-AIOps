"""Agent chat chỉ đọc (G5-06, PRD E.8; trang "Trợ lý AI" của dashboard): `POST /chat`, `POST /chat/stream`,
`GET /chat/sessions`, `GET /chat/sessions/{id}`, `DELETE /chat/sessions/{id}`, `GET /status`.

Graph ở `src/agents/chat_graph.py` (không checkpointer). Lịch sử chat lâu dài (G6-12) trong Postgres
(`src/services/chat_history.py`), gắn với người hỏi; đọc / ghi ở route, `agents/` không biết tới DB:
1. `session_id` đã có mà không phải của người hỏi (hoặc đã ẩn) → 404 `NOT_FOUND` (không lộ là cuộc tồn tại), không
   gọi LLM. Đọc DB lỗi → 503 (không kiểm được chủ cuộc thì không chạy).
2. Đọc `CHAT_HISTORY_TURNS` lượt gần nhất, đưa vào input graph (`history`).
3. Trước khi phát `final` (kể cả trả lời một phần do timeout, câu bị guardrail từ chối): ghi một lượt (câu hỏi, câu trả
   lời đã che, tool call, chi phí). Ghi lỗi → log, vẫn trả câu trả lời. Lỗi giữa chừng (`error`) / client ngắt trước
   `final` → không ghi.
Ba endpoint `/chat/sessions*` chỉ thấy cuộc của chính người gọi (không phải của mình / đã ẩn → 404); không audit vì
chat chỉ đọc.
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
`session_id` trước đó có context). G6-17 H: route cũng đặt `incident_window` (cửa sổ incident, `window_of`) để tool
telemetry của chat mặc định đọc lúc sự cố, không phải "N phút gần nhất".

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

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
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
    CHAT_SESSION_ID_PATTERN,
    ChatRequest,
    ChatResponse,
    ChatSessionDetail,
    ChatSessionSummary,
    ChatStreamError,
    ChatStreamStart,
    ChatStreamStatus,
    ChatToolCall,
)
from src.services import llm_usage, tracing
from src.services.chat_history import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    ChatHistoryStore,
    NewTurn,
    get_chat_history_store,
)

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


def incident_window(incident_id: str) -> dict:
    """Cửa sổ incident cho tool telemetry của chat (G6-17 H, `ChatAnchor.to_state`); {} khi không dựng được."""
    from src.agents.tools.chat_aiops import incident_anchor
    from src.agents.tools.chat_tools import ChatContext

    try:
        anchor = incident_anchor(ChatContext(), incident_id)
    except Exception as e:  # noqa: BLE001 — thiếu cửa sổ thì chat vẫn chạy, tool đọc "N phút gần nhất" như cũ
        logger.warning("chat: không dựng được cửa sổ incident %s — %s", incident_id, e)
        return {}
    return anchor.to_state() if anchor else {}


def incident_summary(incident_id: str) -> str:
    """Tóm tắt incident cho prompt (G5-22) = kết quả tool `get_incident`. Không có incident → ApiError 404."""
    from src.agents.tools.chat_aiops import _get_incident
    from src.agents.tools.chat_tools import ChatContext
    from src.agents.tools.observability import ToolArgError

    try:
        return _get_incident(ChatContext(), incident_id)
    except ToolArgError as e:
        raise ApiError(404, "NOT_FOUND", "incident không tồn tại") from e


NOT_FOUND_SESSION = "cuộc chat không tồn tại"


def _session_not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", NOT_FOUND_SESSION)


async def load_history(store: ChatHistoryStore, request: ChatRequest, user: User) -> list[dict]:
    """Kiểm chủ cuộc rồi đọc `CHAT_HISTORY_TURNS` lượt gần nhất (G6-12). Cuộc của người khác / đã ẩn → 404."""
    try:
        owner = await run_in_threadpool(store.owner_of, request.session_id)
        if owner is not None and (owner.owner != user.username or owner.deleted):
            logger.warning("chat: %s gửi session_id không phải của mình (hoặc đã ẩn)", user.username)
            raise _session_not_found()
        if owner is None:
            return []
        return await run_in_threadpool(store.recent_history, request.session_id, get_settings().chat_history_turns)
    except ApiError:
        raise
    except Exception as exc:
        logger.error("chat: không đọc được lịch sử chat — %s", exc)
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Không đọc được lịch sử chat, thử lại sau") from exc


async def record_turn(store: ChatHistoryStore | None, request: ChatRequest, user: User, out: ChatResponse) -> None:
    """Ghi một lượt sau `final` (G6-12). Lỗi chỉ log: người dùng vẫn nhận câu trả lời."""
    if store is None:
        return
    turn = NewTurn(question=request.message, answer=out.response, tool_calls=out.tool_calls, partial=out.partial,
                   cost_usd=out.cost_usd)
    incident_id = request.context.incident_id if request.context else None
    try:
        await run_in_threadpool(store.append_turn, request.session_id, user.username, turn, incident_id=incident_id)
    except Exception as exc:  # noqa: BLE001 — ghi lịch sử không bao giờ làm hỏng câu trả lời
        logger.error("chat: không ghi được lượt vào lịch sử (session=%s) — %s", request.session_id, exc)


async def chat_events(request: ChatRequest, user: User, *, heartbeat_s: float = HEARTBEAT_S,
                      incident_context: str = "", incident_window: dict | None = None,
                      history: list[dict] | None = None,
                      store: ChatHistoryStore | None = None) -> AsyncIterator[ChatEvent]:
    """Chạy một câu hỏi, phát event theo tiến trình; luôn kết thúc bằng `final` hoặc `error`.

    `history`: các lượt trước của cuộc (route đã kiểm chủ cuộc); `store`: ghi lượt này trước khi phát `final`."""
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
                graph_input = {"query": request.message, "incident_context": incident_context,
                               "incident_window": dict(incident_window or {}), "history": list(history or [])}
                async for mode, chunk in agent.astream(graph_input, stream_mode=["tasks", "updates"]):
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
                final = to_chat_response(state, session_id)
                await record_turn(store, request, user, final)
                yield ChatEvent("final", final)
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
        await record_turn(store, request, user, partial)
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


async def _incident_context(request: ChatRequest) -> tuple[str, dict]:
    """(tóm tắt incident, cửa sổ incident) cho lượt chat cạnh trang incident; chat chung → ("", {})."""
    if not request.context:
        return "", {}
    summary = await run_in_threadpool(incident_summary, request.context.incident_id)  # 404 trước khi stream
    return summary, await run_in_threadpool(incident_window, request.context.incident_id)


async def _check_quota(user: User) -> None:
    """Rate limit theo phút (G5-11, bộ nhớ) rồi trần chi phí theo ngày (G5-15, đọc sổ `llm_usage` trong thread)."""
    try:
        enforce_chat_rate(user.username, get_settings().chat_rate_per_min)
    except ApiError:
        logger.warning("chat rate limit: %s vượt %d câu / phút", user.username, get_settings().chat_rate_per_min)
        raise
    await run_in_threadpool(enforce_chat_daily_budget, user.username)


@router.post("/chat", response_model=ChatResponse, responses=error_responses(401, 404, 429, 503))
async def chat(request: ChatRequest, user: User = Depends(current_user),
               store: ChatHistoryStore = Depends(get_chat_history_store)) -> ChatResponse:
    """Hỏi trợ lý AI (chỉ đọc), trả một lần. Gửi lại `session_id` của câu trả lời trước để hỏi tiếp cuộc đó (backend
    đọc lịch sử trong Postgres, G6-12); `session_id` của người khác / cuộc đã xoá → 404 NOT_FOUND.
    Quá `CHAT_RATE_PER_MIN` câu / phút (G5-11) hoặc hết `CHAT_DAILY_BUDGET_USD` hôm nay (G5-15) → 429 RATE_LIMITED."""
    await _check_quota(user)
    history = await load_history(store, request, user)
    summary, window = await _incident_context(request)
    async with contextlib.aclosing(chat_events(request, user, incident_context=summary, incident_window=window,
                                               history=history, store=store)) as events:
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
               **error_responses(401, 404, 429, 503)},
)
async def chat_stream(request: ChatRequest, user: User = Depends(current_user),
                      store: ChatHistoryStore = Depends(get_chat_history_store)) -> StreamingResponse:
    """Hỏi trợ lý AI (chỉ đọc), stream tiến trình qua SSE (G5-17). `final` có cùng nội dung với body của POST /chat.
    `context.incident_id` (G5-22): chat cạnh trang incident; incident không tồn tại → 404 trước khi mở stream.
    `session_id` của người khác / cuộc đã xoá (G6-12) → 404 NOT_FOUND trước khi mở stream.
    Quá `CHAT_RATE_PER_MIN` câu / phút (G5-11) hoặc hết `CHAT_DAILY_BUDGET_USD` hôm nay (G5-15) → 429 RATE_LIMITED
    trước khi mở stream."""
    await _check_quota(user)
    history = await load_history(store, request, user)
    summary, window = await _incident_context(request)

    async def body() -> AsyncIterator[str]:
        async with contextlib.aclosing(chat_events(request, user, incident_context=summary, incident_window=window,
                                                   history=history, store=store)) as events:
            async for event in events:
                yield sse(event)

    # no-transform: middleware nén (Next.js rewrite) không gom stream; X-Accel-Buffering: nginx không buffer.
    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    return StreamingResponse(body(), media_type="text/event-stream", headers=headers)


SessionId = Path(..., pattern=CHAT_SESSION_ID_PATTERN, description="Id cuộc chat (32 ký tự hex)")


@router.get("/chat/sessions", response_model=list[ChatSessionSummary], responses=error_responses(401))
async def list_chat_sessions(
    limit: int = Query(DEFAULT_LIST_LIMIT, ge=1, le=MAX_LIST_LIMIT),
    cursor: str | None = Query(None, pattern=CHAT_SESSION_ID_PATTERN,
                               description="`id` của cuộc cuối trang trước (trang sau: cũ hơn cuộc đó)"),
    user: User = Depends(current_user),
    store: ChatHistoryStore = Depends(get_chat_history_store),
) -> list[ChatSessionSummary]:
    """Các cuộc chat của chính người gọi (G6-12), mới cập nhật nhất trước; cuộc đã xoá không hiện."""
    return await run_in_threadpool(store.list_sessions, user.username, limit=limit, cursor=cursor)


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionDetail, responses=error_responses(401, 404))
async def get_chat_session(session_id: str = SessionId, user: User = Depends(current_user),
                           store: ChatHistoryStore = Depends(get_chat_history_store)) -> ChatSessionDetail:
    """Một cuộc chat + các lượt hỏi / đáp (G6-12). Không phải của mình / đã xoá → 404 NOT_FOUND."""
    detail = await run_in_threadpool(store.get_session, session_id, user.username)
    if detail is None:
        raise _session_not_found()
    return detail


@router.delete("/chat/sessions/{session_id}", status_code=204, response_class=Response,
               responses=error_responses(401, 404))
async def delete_chat_session(session_id: str = SessionId, user: User = Depends(current_user),
                              store: ChatHistoryStore = Depends(get_chat_history_store)) -> Response:
    """Ẩn một cuộc chat của mình (G6-12, đặt `deleted_at`, không xoá dữ liệu). Không phải của mình / đã xoá → 404."""
    if not await run_in_threadpool(store.delete_session, session_id, user.username):
        raise _session_not_found()
    return Response(status_code=204)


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
