"""Một lời gọi chat LLM trả JSON, kèm token và chi phí (MVP-03).

Gọi thẳng OpenAI API (không dùng LiteLLM: G3-25 đã hủy 25/11); `LLM_BASE_URL` chỉ đặt khi cần endpoint
tương thích OpenAI khác. Model mặc định `gpt-6-luna` (khóa cho bản nộp, PRD §6). Agent chỉ phụ thuộc vào kiểu
`ChatFn`, nên test và ablation thay bằng hàm giả, không cần mạng.

Chi phí: tính theo `LLM_PRICE_INPUT_PER_MTOK` / `LLM_PRICE_CACHED_INPUT_PER_MTOK` / `LLM_PRICE_OUTPUT_PER_MTOK`.
Header `x-litellm-response-cost` vẫn được đọc nếu endpoint có trả (tương thích ngược), OpenAI không trả.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from src.config import Settings, get_settings


@dataclass(frozen=True)
class LLMReply:
    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cached_input_tokens: int = 0  # phần của input_tokens đọc từ prompt cache
    model: str = ""


# messages theo định dạng OpenAI: [{"role": "system"|"user"|"assistant", "content": "..."}]
ChatFn = Callable[[list[dict[str, str]]], Awaitable[LLMReply]]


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


def openai_chat(settings: Settings | None = None, *, timeout_s: float = 120.0) -> ChatFn:
    """ChatFn thật. Ép JSON object; không đặt temperature (model reasoning có thể từ chối)."""
    from openai import AsyncOpenAI  # import muộn: test không cần SDK/mạng

    s = settings or get_settings()
    client = AsyncOpenAI(api_key=s.openai_api_key, base_url=s.llm_base_url or None, timeout=timeout_s, max_retries=1)

    async def chat(messages: list[dict[str, str]]) -> LLMReply:
        raw = await client.chat.completions.with_raw_response.create(
            model=s.model_rca,
            messages=messages,
            response_format={"type": "json_object"},
        )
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
        return LLMReply(
            content=resp.choices[0].message.content or "",
            input_tokens=tin,
            output_tokens=tout,
            cached_input_tokens=tcached,
            cost_usd=cost,
            model=resp.model or s.model_rca,
        )

    return chat
