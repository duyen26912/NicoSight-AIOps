"""Nhóm S — độ tin cậy (S100–S102, SCENARIOS.md §3.S; G5-12).

Pipeline chẩn đoán chạy `diagnose()` + graph thật với LLM / datasource giả bị lỗi: incident KHÔNG bao giờ kẹt ở
`diagnosing`, luôn có `rca` và lý do xác định, và không có thao tác nào tự chạy (chỉ `uncertain` hoặc đề xuất chờ
duyệt). Ngữ cảnh chat nằm trong lịch sử lưu Postgres (G6-12): restart không mất, LLM chỉ nhận vài lượt gần nhất.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from src.api import routes
from src.api.deps import current_user
from src.config import get_settings
from src.main import app
from src.models.auth import User
from tests.conftest import ScriptedChat, make_test_graph
from tests.fixtures import fake_llm
from tests.fixtures.failing_datasource import FailingDataSource
from tests.fixtures.pipeline_env import Env


@pytest.fixture(autouse=True)
def no_recordings(monkeypatch):
    monkeypatch.setattr(get_settings(), "recordings_dir", "")


def settled_uncertain(inc, reason):
    assert inc.status == "uncertain", inc.status
    assert inc.rca is not None and inc.rca.uncertain_reason == reason
    assert inc.timeline[-1].message.startswith("Giao SRE")


def test_s100_llm_failures_end_uncertain_not_stuck():
    cases = [
        (fake_llm.raising(TimeoutError()), "timeout"),
        (fake_llm.raising(RuntimeError("503 Service Unavailable")), "error"),
        (fake_llm.malformed(), "error"),
    ]
    for i, (chat, reason) in enumerate(cases):
        env = Env(chat, FailingDataSource())
        _, inc = env.run(key=f"s100-{i}")
        settled_uncertain(inc, reason)
        assert env.proposals.list_for_incident(inc.id) == []  # lỗi LLM không sinh đề xuất nào


def test_s100_slow_llm_hits_timeout_budget():
    _, inc = Env(fake_llm.sleeping(2), FailingDataSource(), timeout_s=0.5).run()
    settled_uncertain(inc, "timeout")


def test_s101_prometheus_down_ends_uncertain_without_calling_llm():
    for kwargs in ({"fail_metrics": True}, {"fail_topology": True}):
        env = Env(fake_llm.concluding(("metrics", "logs", "traces")), FailingDataSource(**kwargs))
        _, inc = env.run()
        settled_uncertain(inc, "error")
        assert env.chat.calls == 0


def test_s101_jaeger_down_never_stuck_and_never_overclaims():
    # Một nguồn: không đủ bằng chứng → uncertain. Hai nguồn: tối đa `medium` và chỉ chờ duyệt, không tự chạy.
    _, one = Env(fake_llm.concluding(("metrics",)), FailingDataSource(fail_traces=True)).run(key="s101-a")
    settled_uncertain(one, "insufficient_sources")
    env = Env(fake_llm.concluding(("metrics", "logs")), FailingDataSource(fail_traces=True))
    _, two = env.run(key="s101-b")
    assert two.status == "awaiting_approval" and two.rca.confidence == "medium"
    assert all(p.status == "draft" for p in env.proposals.list_for_incident(two.id))


async def test_s102_chat_context_survives_restart_and_stays_bounded(client, monkeypatch):
    """G6-12: ngữ cảnh chat nằm trong store lịch sử (Postgres; ở đây bản bộ nhớ cùng hành vi), không trong graph.
    Dựng lại graph (giả backend restart / deploy) vẫn hỏi tiếp được cuộc cũ; LLM chỉ nhận `CHAT_HISTORY_TURNS` lượt
    gần nhất nên ngữ cảnh không phình theo độ dài cuộc."""
    app.dependency_overrides[current_user] = lambda: User(username="sre1", role="sre")
    monkeypatch.setattr(get_settings(), "chat_history_turns", 2)
    sid = uuid4().hex
    try:
        for i in range(3):
            monkeypatch.setattr(routes, "agent", make_test_graph(ScriptedChat([{"answer": f"đáp {i}"}])))
            r = await client.post("/api/v1/chat", json={"message": f"hỏi {i}", "session_id": sid})
            assert r.status_code == 200, r.text
        chat = ScriptedChat([{"answer": "đáp 3"}])
        monkeypatch.setattr(routes, "agent", make_test_graph(chat))  # "restart": graph mới, không state cũ
        r = await client.post("/api/v1/chat", json={"message": "hỏi 3", "session_id": sid})
        assert r.status_code == 200, r.text
    finally:
        app.dependency_overrides.pop(current_user, None)
    assert [m["content"] for m in chat.calls[0][1:]] == ["hỏi 1", "đáp 1", "hỏi 2", "đáp 2", "hỏi 3"]
