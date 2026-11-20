"""Langfuse Cloud: client dùng chung, trace thử, khai báo giá model (G3-10).

Gắn callback vào agent (bước, token, chi phí theo incident) là việc của G3-14; file này chỉ lo phần hạ tầng:

- `get_langfuse()`: client từ Settings, `None` khi thiếu key → tracing tắt, agent vẫn chạy bình thường.
- `python -m src.services.tracing ping`      : kiểm key + gửi một trace thử (một generation có usage), in URL.
- `python -m src.services.tracing sync-price`: upsert model `gpt-6-luna` vào project Langfuse của key đang dùng,
  giá lấy đúng từ `LLM_PRICE_*` của backend → cost trên Langfuse = cost backend tự tính.

Quy ước usage khi ghi generation (G3-14 phải theo, khớp `cost_from_usage`):
  input              = prompt_tokens − cached_tokens  (giá LLM_PRICE_INPUT_PER_MTOK)
  input_cached_tokens = cached_tokens                 (giá LLM_PRICE_CACHED_INPUT_PER_MTOK)
  output             = completion_tokens              (giá LLM_PRICE_OUTPUT_PER_MTOK)

Chính sách dữ liệu (infra/README.md, mục Langfuse): trace không được chứa API key, kubeconfig, token,
hash mật khẩu hay DATABASE_URL. `redact()` là lớp chặn cuối, áp lên mọi input/output gửi đi.
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from src.config import Settings, get_settings

if TYPE_CHECKING:
    from langfuse import Langfuse

# Khớp model_rca; regex của Langfuse (Postgres) — không phân biệt hoa thường, khớp nguyên tên.
MODEL_MATCH_PATTERN = r"(?i)^(openai/)?gpt-6-luna$"

_SECRET_PATTERNS = [
    re.compile(r"\b(sk|pk)-lf-[A-Za-z0-9-]{8,}"),  # key Langfuse
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),  # key OpenAI / LiteLLM
    re.compile(r"\$argon2id\$[^\s\"']+"),  # hash mật khẩu
    re.compile(r"postgres(?:ql)?://[^\s\"']+"),  # DATABASE_URL (có mật khẩu)
    re.compile(r"(?i)\b(bearer|token:)\s*[A-Za-z0-9._~+/=-]{16,}"),  # bearer / token SA trong kubeconfig
    re.compile(r"(?i)(certificate-authority-data|client-key-data):\s*\S+"),
]


def langfuse_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)


@lru_cache
def get_langfuse() -> Langfuse | None:
    s = get_settings()
    if not langfuse_enabled(s):
        return None
    from langfuse import Langfuse  # import muộn: test và môi trường không có key không cần SDK

    return Langfuse(
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key,
        base_url=s.langfuse_base_url,
        environment=s.langfuse_tracing_environment,
        release=s.app_version,
        mask=lambda *, data, **_: redact(data),
    )


def redact(data: Any) -> Any:
    """Thay chuỗi trông như secret bằng [REDACTED], đệ quy qua dict/list."""
    if isinstance(data, str):
        for pat in _SECRET_PATTERNS:
            data = pat.sub("[REDACTED]", data)
        return data
    if isinstance(data, dict):
        return {k: redact(v) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return type(data)(redact(v) for v in data)
    return data


def price_per_unit(settings: Settings) -> dict[str, float]:
    """Giá USD / token theo từng loại usage (Langfuse tính giá theo đơn vị, không theo 1M)."""
    return {
        "input": settings.llm_price_input_per_mtok / 1_000_000,
        "input_cached_tokens": settings.llm_price_cached_input_per_mtok / 1_000_000,
        "output": settings.llm_price_output_per_mtok / 1_000_000,
    }


def _custom_model_ids(client: Langfuse, model_name: str) -> list[str]:
    """Id các model do project tự khai báo (không phải model dựng sẵn của Langfuse) có tên `model_name`."""
    ids: list[str] = []
    page = 1
    while True:
        res = client.api.models.list(page=page, limit=100)
        ids += [m.id for m in res.data if m.model_name == model_name and not m.is_langfuse_managed]
        if page >= (res.meta.total_pages or 1):
            return ids
        page += 1


def sync_model_price(client: Langfuse, settings: Settings) -> str:
    """Khai báo giá model_rca vào project của key đang dùng; chạy lại chỉ ghi đè, không tạo bản trùng.

    Id model là duy nhất trên toàn Langfuse (không theo project) nên không đặt id cố định: tìm bản custom
    cùng tên trong project, có thì ghi đè (upsert), chưa có thì tạo (server sinh id). Trả về id.
    """
    from langfuse.api import PricingTierInput

    spec = {
        "model_name": settings.model_rca,
        "match_pattern": MODEL_MATCH_PATTERN,
        "unit": "TOKENS",
        "pricing_tiers": [
            PricingTierInput(
                name="Standard", is_default=True, priority=0, conditions=[], prices=price_per_unit(settings)
            )
        ],
    }
    existing = _custom_model_ids(client, settings.model_rca)
    if existing:
        return client.api.models.upsert(existing[0], **spec).id
    return client.api.models.create(**spec).id


def ping(client: Langfuse, settings: Settings) -> str:
    """Gửi một trace thử: generation 1000 token input (200 cached) + 100 output, không gọi LLM thật."""
    from src.agents.llm_client import cost_from_usage

    with client.start_as_current_observation(name="g3-10-ping", as_type="span", input={"check": "langfuse"}) as span:
        with client.start_as_current_observation(
            name="ping-generation",
            as_type="generation",
            model=settings.model_rca,
            usage_details={"input": 800, "input_cached_tokens": 200, "output": 100},
        ) as gen:
            gen.update(output={"ok": True}, metadata={"backend_cost_usd": cost_from_usage(settings, 1000, 100, 200)})
        span.update(output={"ok": True})
        url = client.get_trace_url()
    client.flush()
    return url or ""


def _main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in {"ping", "sync-price"}:
        print("cách dùng: python -m src.services.tracing ping | sync-price", file=sys.stderr)
        return 2
    s = get_settings()
    client = get_langfuse()
    if client is None:
        print("thiếu LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY: tracing đang tắt", file=sys.stderr)
        return 1
    if not client.auth_check():
        print(f"key không hợp lệ với {s.langfuse_base_url}", file=sys.stderr)
        return 1
    if cmd == "sync-price":
        model_id = sync_model_price(client, s)
        print(f"OK: model {s.model_rca} (id {model_id}, {MODEL_MATCH_PATTERN}) giá/token {price_per_unit(s)}")
    else:
        print(f"OK: trace thử ({s.langfuse_tracing_environment}) {ping(client, s)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
