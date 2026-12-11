"""G7-06: số lần OpenAI SDK thử lại lỗi tạm thời lấy từ `LLM_MAX_RETRIES` (mặc định 5), cho chat và embedding.

Backoff hàm mũ là của SDK; ở đây chỉ kiểm client được dựng với đúng `max_retries` và timeout không đổi.
"""

import sys
import types

import pytest
from pydantic import ValidationError

from src.config import Settings


def _capture_clients(monkeypatch) -> list[dict]:
    made: list[dict] = []

    class Client:
        def __init__(self, **kw):
            made.append(kw)

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(AsyncOpenAI=Client, OpenAI=Client))
    return made


def test_default_is_five():
    assert Settings(_env_file=None).llm_max_retries == 5


@pytest.mark.parametrize("bad", [-1, 11])
def test_out_of_range_rejected(bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_max_retries=bad)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    assert Settings(_env_file=None).llm_max_retries == 3


def test_openai_chat_uses_configured_retries(monkeypatch):
    from src.agents.llm_client import openai_chat

    made = _capture_clients(monkeypatch)
    openai_chat(Settings(_env_file=None, openai_api_key="sk-test"), timeout_s=42.0)
    openai_chat(Settings(_env_file=None, openai_api_key="sk-test", llm_max_retries=2))
    assert [m["max_retries"] for m in made] == [5, 2]
    assert made[0]["timeout"] == 42.0  # timeout mỗi request giữ nguyên


def test_embedder_uses_configured_retries(monkeypatch):
    from src.services.vector_store import OpenAIEmbedder

    made = _capture_clients(monkeypatch)
    OpenAIEmbedder(Settings(_env_file=None, openai_api_key="sk-test"))
    OpenAIEmbedder(Settings(_env_file=None, openai_api_key="sk-test", llm_max_retries=0))
    assert [m["max_retries"] for m in made] == [5, 0]
    assert made[0]["timeout"] == 30.0
