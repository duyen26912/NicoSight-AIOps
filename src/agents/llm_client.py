"""Một lời gọi chat LLM trả JSON, kèm token và chi phí (MVP-03).

Gọi thẳng OpenAI API (không dùng LiteLLM: G3-25 đã hủy 25/11); `LLM_BASE_URL` chỉ đặt khi cần endpoint
tương thích OpenAI khác. Model mặc định `gpt-6-luna` (khóa cho bản nộp, PRD §6). Agent chỉ phụ thuộc vào kiểu
`ChatFn`, nên test và ablation thay bằng hàm giả, không cần mạng.

Chi phí: tính theo `LLM_PRICE_INPUT_PER_MTOK` / `LLM_PRICE_CACHED_INPUT_PER_MTOK` / `LLM_PRICE_OUTPUT_PER_MTOK`.
Header `x-litellm-response-cost` vẫn được đọc nếu endpoint có trả (tương thích ngược), OpenAI không trả.

G4-02: `openai_chat(tools=...)` bật native tool calling (schema từ `tools/observability.py`); tool call model
trả về nằm ở `LLMReply.tool_calls`. Không truyền `tools` thì hành vi y như bản 1 lần gọi.

G5-02: mỗi lời gọi thật (thành công hoặc lỗi) được ghi vào sổ chi phí `llm_usage` (`src/services/llm_usage.py`);
ghi sổ lỗi không làm hỏng lời gọi.
"""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from src.config import Settings, get_settings
from src.services import llm_usage


@dataclass(frozen=True)
class ToolCall:
    """Một tool call model yêu cầu. `arguments` = None khi chuỗi JSON tham số hỏng (giữ nguyên ở `raw_arguments`)."""

    id: str
    name: str
    arguments: dict | None
    raw_arguments: str = ""


@dataclass(frozen=True)
class LLMReply:
    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cached_input_tokens: int = 0  # phần của input_tokens đọc từ prompt cache
    model: str = ""
    tool_calls: tuple[ToolCall, ...] = ()  # chỉ có khi gọi với tools (native tool calling)


# messages theo định dạng OpenAI: [{"role": "system"|"user"|"assistant"|"tool", "content": "...", ...}]
ChatFn = Callable[[list[dict[str, Any]]], Awaitable[LLMReply]]


def parse_tool_arguments(raw: str | None) -> dict | None:
    """Chuỗi `arguments` của tool call → dict; hỏng / không phải object → None."""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def cost_from_usage(settings: Settings, input_tokens: int, output_tokens: int, cached_input_tokens: int = 0) -> float:
    """`input_tokens` là tổng prompt_tokens (đã gồm phần cache, như OpenAI trả về)."""
    cached = min(max(cached_input_tokens, 0), input_tokens)
    return (
        (input_tokens - cached) * settings.llm_price_input_per_mtok
        + cached * settings.llm_price_cached_input_per_mtok
        + output_tokens * settings.llm_price_output_per_mtok
    ) / 1_000_000


def llm_configured(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(s.openai_api_key) and not s.openai_api_key.startswith("sk-your")


def openai_chat(
    settings: Settings | None = None,
    *,
    timeout_s: float = 120.0,
    tools: list[dict] | None = None,
    tool_choice: str | dict | None = None,
    parallel_tool_calls: bool | None = None,
    json_mode: bool = True,
) -> ChatFn:
    """ChatFn thật. Mặc định ép JSON object; không đặt temperature (model reasoning có thể từ chối).

    `tools` (+ `tool_choice`, `parallel_tool_calls`): native tool calling. `json_mode=False` bỏ `response_format`
    (một số endpoint không cho kết hợp với tools; smoke test G4-02.1 kiểm)."""
    from openai import AsyncOpenAI  # import muộn: test không cần SDK/mạng

    s = settings or get_settings()
    client = AsyncOpenAI(api_key=s.openai_api_key, base_url=s.llm_base_url or None, timeout=timeout_s,
                         max_retries=s.llm_max_retries)
    extra: dict[str, Any] = {}
    if json_mode:
        extra["response_format"] = {"type": "json_object"}
    if s.llm_reasoning_effort:
        extra["reasoning_effort"] = s.llm_reasoning_effort
    if tools:
        extra["tools"] = tools
        if tool_choice is not None:
            extra["tool_choice"] = tool_choice
        if parallel_tool_calls is not None:
            extra["parallel_tool_calls"] = parallel_tool_calls

    async def chat(messages: list[dict[str, Any]]) -> LLMReply:
        t0 = time.monotonic()
        try:
            reply = await _call(messages)
        except Exception as exc:
            await llm_usage.arecord(llm_usage.error_event("llm", s.model_rca, exc, latency_ms=llm_usage.elapsed_ms(t0)))
            raise
        await llm_usage.arecord(llm_usage.llm_event(reply, latency_ms=llm_usage.elapsed_ms(t0)))
        return reply

    async def _call(messages: list[dict[str, Any]]) -> LLMReply:
        raw = await client.chat.completions.with_raw_response.create(model=s.model_rca, messages=messages, **extra)
        resp = raw.parse()
        usage = resp.usage
        tin = usage.prompt_tokens if usage else 0
        tout = usage.completion_tokens if usage else 0
        details = getattr(usage, "prompt_tokens_details", None) if usage else None
        tcached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
        header_cost = raw.headers.get("x-litellm-response-cost")
        try:
            cost = float(header_cost) if header_cost else cost_from_usage(s, tin, tout, tcached)
        except ValueError:
            cost = cost_from_usage(s, tin, tout, tcached)
        msg = resp.choices[0].message
        calls = tuple(
            ToolCall(id=tc.id, name=tc.function.name, arguments=parse_tool_arguments(tc.function.arguments),
                     raw_arguments=tc.function.arguments or "")
            for tc in (getattr(msg, "tool_calls", None) or [])
            if getattr(tc, "function", None) is not None
        )
        return LLMReply(
            content=msg.content or "",
            input_tokens=tin,
            output_tokens=tout,
            cached_input_tokens=tcached,
            cost_usd=cost,
            model=resp.model or s.model_rca,
            tool_calls=calls,
        )

    return chat
