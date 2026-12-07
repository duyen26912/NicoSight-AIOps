"""Shared fixtures — mock LLM qua injection, KHÔNG gọi API thật.

Vì sao tồn tại: graph chat nhận `chat_fn` / `context_factory` injectable nên test không gọi OpenAI hay cluster —
mock đúng tầng (tại seam), phần graph được test thật.
"""

import os
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Unit/API tests must not inherit a developer's runtime DB from .env.
# Real Postgres tests opt in explicitly via TEST_DATABASE_URL fixtures.
os.environ["DATABASE_URL"] = ""
# Cũng không kế thừa key thật trong .env của máy dev: test không được gọi OpenAI (tốn tiền, kết quả không tất định)
# hay gửi trace lên Langfuse. Test cần key thì tự truyền Settings(openai_api_key=...) / monkeypatch.
os.environ["OPENAI_API_KEY"] = ""
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
# G5-01: test không được bắn tin vào channel Slack thật đặt trong .env của máy dev.
os.environ["SLACK_WEBHOOK_URL"] = ""
# Luồng quét hết hạn đề xuất dùng service thật của tiến trình: tắt để không chen vào test dùng đồng hồ giả.
os.environ["PROPOSAL_EXPIRY_SWEEP_SECONDS"] = "0"

from src.agents.chat_graph import build_graph
from src.agents.llm_client import LLMReply

pytest_plugins = ["tests.fixtures.postgres"]


@pytest.fixture(autouse=True)
def _reset_chat_rate_limit():
    """G5-11: bộ đếm rate limit chat là global trong tiến trình; mỗi test bắt đầu với 0 lượt."""
    from src.api.rate_limit import chat_limiter

    chat_limiter.reset()
    yield
    chat_limiter.reset()


@pytest.fixture(autouse=True)
def _reset_chat_history():
    """G6-12: test không DB dùng store lịch sử chat trong bộ nhớ process; mỗi test bắt đầu không có cuộc nào."""
    from src.services.chat_history import memory_store

    memory_store().clear()
    yield
    memory_store().clear()


class ScriptedChat:
    """LLM giả cho agent chat (G5-06): phát lần lượt các reply cho sẵn, ghi lại messages mỗi lần gọi.

    Phần tử là dict (dump thành JSON), chuỗi (nội dung thô) hoặc `LLMReply`. Hết reply → AssertionError (graph lặp
    nhiều hơn dự kiến)."""

    def __init__(self, replies: list, cost: float = 0.001):
        self.replies = list(replies)
        self.cost = cost
        self.calls: list[list[dict]] = []

    async def __call__(self, messages) -> LLMReply:
        import json

        self.calls.append(messages)
        if not self.replies:
            raise AssertionError("ScriptedChat hết reply — graph loop nhiều hơn dự kiến")
        r = self.replies.pop(0)
        if isinstance(r, LLMReply):
            return r
        content = json.dumps(r, ensure_ascii=False) if isinstance(r, dict) else r
        return LLMReply(content=content, cost_usd=self.cost, model="fake")


class AlwaysToolChat(ScriptedChat):
    """Luôn đòi gọi tool — test hết vòng / trần chi phí."""

    def __init__(self, call: dict | None = None, cost: float = 0.001, final: str = "trả lời từ dữ kiện đã có"):
        super().__init__([], cost)
        self.call = call or {"name": "list_services", "args": {}}
        self.final = final

    async def __call__(self, messages) -> LLMReply:
        import json

        self.calls.append(messages)
        if "Đã hết lượt gọi tool" in messages[-1]["content"]:
            return LLMReply(content=json.dumps({"answer": self.final}), cost_usd=self.cost)
        return LLMReply(content=json.dumps({"thought": "cần thêm", "tool_calls": [self.call]}), cost_usd=self.cost)


def chat_context_factory(ds=None, **settings):
    """ChatContext với datasource giả (không gọi cluster), RAG tắt trừ khi truyền rag_enabled."""
    from src.agents.tools.chat_tools import ChatContext
    from src.config import Settings
    from tests.fixtures.fake_datasource import FakeDataSource

    ds = ds or FakeDataSource()
    end = ds.window().end
    settings.setdefault("rag_enabled", False)
    s = Settings(_env_file=None, **settings)
    return lambda: ChatContext(settings=s, datasource_factory=lambda: ds, clock=lambda: end)


def make_test_graph(chat, *, ds=None, max_iterations: int = 6, **settings):
    """Graph chat với LLM giả + datasource giả — helper dùng chung các test agent / route. Không checkpointer (G6-12):
    `history` truyền qua input."""
    from src.config import Settings

    s = Settings(_env_file=None, **settings)
    return build_graph(
        chat_fn=chat,
        context_factory=chat_context_factory(ds),
        settings_fn=lambda: s,
        max_iterations=max_iterations,
    )


WEBHOOK_TOKEN = "test-webhook-token-" + "w" * 16


@pytest.fixture
def webhook_auth(monkeypatch) -> dict[str, str]:
    """G3-22: đặt ALERTMANAGER_WEBHOOK_TOKEN cho test, trả header Authorization để gửi kèm webhook Alertmanager."""
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "alertmanager_webhook_token", WEBHOOK_TOKEN)
    return {"Authorization": f"Bearer {WEBHOOK_TOKEN}"}


@pytest_asyncio.fixture
async def client():
    """Async HTTP client for testing API endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
def mock_llm():
    """Mock LLM to avoid calling OpenAI during tests."""
    mock = AsyncMock()
    mock.ainvoke.return_value = AsyncMock(content="Mocked LLM response")
    return mock



# Import cuối file để tránh circular import khi conftest được load sớm.
from src.main import app  # noqa: E402
