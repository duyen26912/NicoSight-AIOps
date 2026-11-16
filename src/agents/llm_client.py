"""Một lời gọi chat LLM trả JSON, kèm token và chi phí (MVP-03).

Gọi qua API tương thích OpenAI, nên chạy được cả qua LiteLLM proxy (đặt `LLM_BASE_URL`) lẫn
gọi thẳng. Model mặc định `gpt-6-luna` (khóa cho bản nộp, PRD §6). Agent chỉ phụ thuộc vào kiểu
`ChatFn`, nên test và ablation thay bằng hàm giả, không cần mạng.

Chi phí: ưu tiên header `x-litellm-response-cost` của LiteLLM proxy; không có thì tính theo
`LLM_PRICE_INPUT_PER_MTOK` / `LLM_PRICE_OUTPUT_PER_MTOK`.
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
    model: str = ""


# messages theo định dạng OpenAI: [{"role": "system"|"user"|"assistant", "content": "..."}]
ChatFn = Callable[[list[dict[str, str]]], Awaitable[LLMReply]]


def cost_from_usage(settings: Settings, input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * settings.llm_price_input_per_mtok + output_tokens * settings.llm_price_output_per_mtok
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
        header_cost = raw.headers.get("x-litellm-response-cost")
        try:
            cost = float(header_cost) if header_cost else cost_from_usage(s, tin, tout)
        except ValueError:
            cost = cost_from_usage(s, tin, tout)
        return LLMReply(
            content=resp.choices[0].message.content or "",
            input_tokens=tin,
            output_tokens=tout,
            cost_usd=cost,
            model=resp.model or s.model_rca,
        )

    return chat
