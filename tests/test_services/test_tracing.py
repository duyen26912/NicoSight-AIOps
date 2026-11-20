"""G3-10: Langfuse tắt khi thiếu key, giá khớp backend, redact secret. Không gọi mạng."""

from __future__ import annotations

import pytest

from src.agents.llm_client import cost_from_usage
from src.config import Settings
from src.services import tracing


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


@pytest.mark.parametrize(
    ("pk", "sk", "enabled"),
    [("", "", False), ("pk-lf-x", "", False), ("", "sk-lf-x", False), ("pk-lf-x", "sk-lf-x", True)],
)
def test_enabled_only_with_both_keys(pk: str, sk: str, enabled: bool) -> None:
    assert tracing.langfuse_enabled(_settings(langfuse_public_key=pk, langfuse_secret_key=sk)) is enabled


def test_get_langfuse_none_without_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing, "get_settings", lambda: _settings())
    tracing.get_langfuse.cache_clear()
    try:
        assert tracing.get_langfuse() is None
    finally:
        tracing.get_langfuse.cache_clear()


def test_default_prices_are_gpt6_luna() -> None:
    s = _settings()
    assert (s.llm_price_input_per_mtok, s.llm_price_cached_input_per_mtok, s.llm_price_output_per_mtok) == (
        0.05,
        0.005,
        0.25,
    )


def test_langfuse_price_matches_backend_cost() -> None:
    """Cost Langfuse tính từ usage_details theo quy ước của tracing.py phải bằng cost_from_usage."""
    s = _settings()
    prompt, cached, completion = 12_345, 4_000, 678
    usage = {"input": prompt - cached, "input_cached_tokens": cached, "output": completion}
    price = tracing.price_per_unit(s)
    langfuse_cost = sum(usage[k] * price[k] for k in usage)
    assert langfuse_cost == pytest.approx(cost_from_usage(s, prompt, completion, cached))


def test_cached_tokens_clamped() -> None:
    s = _settings()
    assert cost_from_usage(s, 100, 0, 500) == pytest.approx(100 * 0.005 / 1e6)
    assert cost_from_usage(s, 100, 0, -5) == pytest.approx(100 * 0.05 / 1e6)


def test_redact_removes_secrets() -> None:
    data = {
        "msg": "key sk-lf-3b755c88-c9e5-488c and sk-abcdefghijklmnopqrstuv",
        "nested": ["postgresql://aiops_runtime:pw@host:5432/aiops", "$argon2id$v=19$m=65536$abc$def"],
        "kube": "token: eyJhbGciOiJSUzI1NiIsImtpZCI6Ij",
        "ok": "checkoutservice latency p99 2.3s",
        "n": 3,
    }
    out = tracing.redact(data)
    flat = repr(out)
    for leaked in ("sk-lf-3b75", "sk-abcdef", "aiops_runtime:pw", "argon2id", "eyJhbGci"):
        assert leaked not in flat
    assert out["ok"] == data["ok"] and out["n"] == 3
