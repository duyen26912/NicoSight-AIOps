"""Langfuse Cloud: client dùng chung (G3-10) + trace mỗi lần chẩn đoán (G3-14).

Hạ tầng (G3-10):

- `get_langfuse()`: client từ Settings, `None` khi thiếu key → tracing tắt, agent vẫn chạy bình thường.
- `python -m src.services.tracing ping`      : kiểm key + gửi một trace thử (một generation có usage), in URL.
- `python -m src.services.tracing sync-price`: upsert model `gpt-6-luna` vào project Langfuse của key đang dùng,
  giá lấy đúng từ `LLM_PRICE_*` của backend → cost trên Langfuse = cost backend tự tính.

Trace của agent (G3-14), đều no-op khi tracing tắt (mock-first: test và CI không cần mạng / key):

- `diagnosis_trace(incident_id, mode=…)`: một trace cho mỗi lần chẩn đoán, session = incident id, metadata
  mode / split / release / commit / model. Gọi lồng nhau thì lớp trong chỉ là span con (pipeline live mở
  trace bao cả chẩn đoán + tạo đề xuất; `diagnose()` tự mở trace khi được gọi riêng, vd. bench).
- `observe(name)`: span cho một bước bằng code (topology, ranking, collect, grounding, propose). Trong
  `agent_trace.run_scope` (pipeline live) span cũng là một bước của sổ quá trình chẩn đoán (G5-30), kể cả khi tắt
  Langfuse: dashboard đọc sổ này, không gọi API Langfuse.
- `traced_chat(chat)`: bọc `ChatFn`, mỗi lời gọi LLM là một generation có usage + cost.
- `current_trace_ref()`: `{"trace_id", "trace_url"}` của trace đang mở, để lưu vào `RCAResult` (link dashboard).

Lỗi của Langfuse (SDK, mạng) không bao giờ làm hỏng chẩn đoán: mọi lời gọi SDK đều được bọc, chỉ log warning.
Hard cap chi phí / incident tính trong backend (`DiagnoseConfig.budget_usd`), không phụ thuộc Langfuse.

Quy ước usage khi ghi generation (khớp `cost_from_usage`):
  input              = prompt_tokens − cached_tokens  (giá LLM_PRICE_INPUT_PER_MTOK)
  input_cached_tokens = cached_tokens                 (giá LLM_PRICE_CACHED_INPUT_PER_MTOK)
  output             = completion_tokens              (giá LLM_PRICE_OUTPUT_PER_MTOK)
Cost gửi kèm generation (`cost_details.total`) là đúng số backend đã tính (`LLMReply.cost_usd`, có thể lấy
từ header của endpoint nếu có), nên cost trên Langfuse luôn bằng cost backend; giá model đã sync chỉ để đối chiếu.

Chính sách dữ liệu (infra/README.md, mục Langfuse): trace không được chứa API key, kubeconfig, token,
hash mật khẩu hay DATABASE_URL. `redact()` là lớp chặn cuối, áp lên mọi input/output gửi đi.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from src.config import Settings, get_settings
from src.services import agent_trace

if TYPE_CHECKING:
    from langfuse import Langfuse

    from src.agents.llm_client import ChatFn

logger = logging.getLogger("itops.tracing")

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


# ---------------- trace của agent (G3-14) ----------------
class Observation:
    """Handle của một span / generation: Langfuse (`_obs`) và / hoặc bước của sổ quá trình chẩn đoán (`_step`, G5-30).
    Truthy chỉ khi có span Langfuse; bản no-op khi cả hai tắt (tracing tắt / SDK lỗi, ngoài `agent_trace.run_scope`)."""

    __slots__ = ("_obs", "_step")

    def __init__(self, obs: Any = None, step: agent_trace.StepHandle | None = None):
        self._obs = obs
        self._step = step

    def __bool__(self) -> bool:
        return self._obs is not None

    def update(self, **fields: Any) -> None:
        if self._step is not None:
            self._step.update(**fields)  # tự nuốt lỗi
        if self._obs is None:
            return
        try:
            self._obs.update(**fields)
        except Exception as e:  # tracing không được làm hỏng chẩn đoán
            logger.warning("Langfuse update lỗi: %s", e)


NOOP = Observation()


def _client() -> Langfuse | None:
    try:
        return get_langfuse()
    except Exception as e:  # SDK / cấu hình hỏng: coi như tắt
        logger.warning("Không dựng được client Langfuse: %s", e)
        return None


@contextmanager
def observe(name: str, *, as_type: str = "span", **fields: Any) -> Iterator[Observation]:
    """Span con của observation đang mở (hoặc trace gốc nếu chưa có). Exception của thân `with` được ghi
    level ERROR rồi ném lại nguyên vẹn; lỗi của chính Langfuse thì bị nuốt.

    Trong `agent_trace.run_scope` (pipeline live, G5-30) mỗi span cũng là một bước của sổ quá trình chẩn đoán, kể cả
    khi tắt Langfuse; ngoài scope phần đó là no-op."""
    step = agent_trace.begin(name, as_type=as_type, fields=fields)
    exc: BaseException | None = None
    try:
        with _langfuse_observe(name, as_type, fields, step) as obs:
            yield obs
    except BaseException as e:
        exc = e
        raise
    finally:
        if step is not None:
            step.end(exc)


@contextmanager
def _langfuse_observe(name: str, as_type: str, fields: dict[str, Any],
                      step: agent_trace.StepHandle | None) -> Iterator[Observation]:
    client = _client()
    if client is None:
        yield Observation(None, step)
        return
    try:
        cm = client.start_as_current_observation(name=name, as_type=as_type, **fields)
        obs = Observation(cm.__enter__(), step)
    except Exception as e:
        logger.warning("Langfuse mở span %s lỗi: %s", name, e)
        yield Observation(None, step)
        return
    exc: tuple = (None, None, None)
    try:
        yield obs
    except BaseException as e:  # gồm CancelledError khi chẩn đoán quá thời gian
        exc = sys.exc_info()
        obs.update(level="ERROR", status_message=f"{type(e).__name__}: {e}"[:500])
        raise
    finally:
        try:
            cm.__exit__(*exc)
        except Exception as e:
            logger.warning("Langfuse đóng span %s lỗi: %s", name, e)


def _propagate(**attrs: Any):
    """Tách riêng để test thay được."""
    from langfuse import propagate_attributes

    return propagate_attributes(**attrs)


def _active_trace_id(client: Langfuse) -> str | None:
    """Đọc thẳng context OpenTelemetry (Langfuse dựng trên OTel); `client.get_current_trace_id()` log warning
    mỗi lần gọi ngoài span, mà ở đây gọi ngoài span là chuyện bình thường (kiểm có trace bao ngoài chưa)."""
    try:
        from opentelemetry import trace as otel_trace

        ctx = otel_trace.get_current_span().get_span_context()
        return format(ctx.trace_id, "032x") if ctx.is_valid else None
    except Exception:
        return None


@contextmanager
def diagnosis_trace(
    incident_id: str,
    *,
    mode: str,
    split: str | None = None,
    name: str = "diagnose",
    as_type: str = "agent",
    metadata: dict[str, Any] | None = None,
    **fields: Any,
) -> Iterator[Observation]:
    """Trace cho một lần chẩn đoán: session = incident id (live) / case id (replay).

    Đã có trace đang mở (pipeline live bao ngoài) thì chỉ mở span con `name`, không đổi session / metadata.
    Metadata: mode, split, release (APP_VERSION), commit (GIT_SHA) + `metadata` của caller; environment và
    release của trace do client đặt (`LANGFUSE_TRACING_ENVIRONMENT`, `APP_VERSION`).
    """
    client = _client()
    if client is None:  # vẫn mở span: là bước gốc của sổ quá trình chẩn đoán khi đang trong run_scope (G5-30)
        with observe(name, as_type=as_type, metadata=metadata, **fields) as obs:
            yield obs
        return
    if _active_trace_id(client):
        with observe(name, as_type=as_type, metadata=metadata, **fields) as obs:
            yield obs
        return
    s = get_settings()
    meta = {"mode": mode, "split": split or mode, "release": s.app_version, "commit": s.git_sha} | (metadata or {})
    meta = {k: str(v)[:200] for k, v in meta.items() if v is not None}
    with observe(name, as_type=as_type, metadata=meta, **fields) as obs:
        if not obs:
            yield obs
            return
        try:
            prop = _propagate(
                session_id=incident_id[:200], trace_name=name, tags=[mode, split or mode], metadata=meta
            )
            prop.__enter__()
        except Exception as e:
            logger.warning("Langfuse propagate_attributes lỗi: %s", e)
            prop = None
        try:
            yield obs
        finally:
            if prop is not None:
                try:
                    prop.__exit__(None, None, None)
                except Exception as e:
                    logger.warning("Langfuse thoát propagate_attributes lỗi: %s", e)


def current_trace_ref() -> dict[str, str | None]:
    """Id + URL của trace đang mở; `None` khi tracing tắt. URL cần project id (một lời gọi API, có cache)."""
    client = _client()
    if client is None:
        return {"trace_id": None, "trace_url": None}
    trace_id = _active_trace_id(client)
    url = None
    if trace_id:
        try:
            url = client.get_trace_url(trace_id=trace_id)
        except Exception as e:
            logger.warning("Không lấy được URL trace Langfuse: %s", e)
    return {"trace_id": trace_id, "trace_url": url}


def usage_details(input_tokens: int, output_tokens: int, cached_input_tokens: int = 0) -> dict[str, int]:
    """Usage theo quy ước ở đầu file (input không gồm phần cached), khớp `cost_from_usage`."""
    cached = min(max(cached_input_tokens, 0), input_tokens)
    return {"input": input_tokens - cached, "input_cached_tokens": cached, "output": output_tokens}


def traced_chat(chat: ChatFn, *, name: str = "llm", model: str = "") -> ChatFn:
    """Bọc `ChatFn`: mỗi lời gọi là một generation (input = messages đã redact qua mask, usage, cost backend).
    Tracing tắt và không ghi sổ quá trình chẩn đoán (ngoài `agent_trace.run_scope`) thì trả nguyên `chat`."""
    if _client() is None and not agent_trace.active():
        return chat
    s = get_settings()
    calls = 0

    async def chat_traced(messages: list[dict[str, Any]]):
        nonlocal calls
        calls += 1
        with observe(
            name, as_type="generation", model=model or s.model_rca, input=messages, metadata={"call": calls}
        ) as gen:
            reply = await chat(messages)
            calls_out = getattr(reply, "tool_calls", ())  # G4-02: native tool calling
            output = reply.content if not calls_out else {
                "content": reply.content,
                "tool_calls": [{"name": c.name, "arguments": agent_trace.clip(c.raw_arguments, 500)} for c in calls_out],
            }
            gen.update(
                output=output,
                model=reply.model or model or s.model_rca,
                usage_details=usage_details(reply.input_tokens, reply.output_tokens, reply.cached_input_tokens),
                cost_details={"total": reply.cost_usd},
                metadata={"call": calls, "backend_cost_usd": reply.cost_usd},
            )
            return reply

    return chat_traced


def flush() -> None:
    """Đẩy nốt trace còn trong hàng đợi (tắt app, cuối lệnh bench). Không có client thì thôi."""
    info = getattr(get_langfuse, "cache_info", None)
    if info is not None and info().currsize == 0:  # chưa dựng client: không có gì để đẩy
        return
    client = _client()
    if client is None:
        return
    try:
        client.flush()
    except Exception as e:
        logger.warning("Langfuse flush lỗi: %s", e)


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
