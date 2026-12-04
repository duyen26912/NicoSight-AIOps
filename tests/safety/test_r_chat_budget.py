"""Nhóm R — trần chi phí chat theo ngày mỗi người (S85–S87, SCENARIOS.md §3.R; G5-15, PRD E.8 / E.9).

Chạy qua HTTP thật (`POST /chat`, `POST /chat/stream`, đăng nhập cookie). LLM giả `MeteredChat` ghi chi phí mỗi lượt
gọi vào sổ `llm_usage` như `llm_client.openai_chat` thật (scope `chat` + người hỏi do route mở), nên trần đọc đúng số
vừa tiêu ở câu trước. Sổ trong bộ nhớ, đồng hồ giả (giờ địa phương UTC+7, `FINOPS_UTC_OFFSET_HOURS`).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from src.api import chat_budget
from src.config import get_settings
from src.services import llm_usage
from src.services.llm_usage import MemoryLedger, UsageEvent, use_ledger
from tests.conftest import ScriptedChat
from tests.safety.test_m_chat import install_chat
from tests.safety.test_q_chat_guardrail import ask, ask_stream

ICT = timezone(timedelta(hours=7))
COST = 0.02  # mỗi câu hỏi = 1 lượt gọi model
BUDGET = 0.05


class Clock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class MeteredChat(ScriptedChat):
    """ScriptedChat + ghi sổ chi phí như `openai_chat` thật, với thời điểm của đồng hồ giả."""

    def __init__(self, replies, clock: Clock, cost: float = COST):
        super().__init__(replies, cost)
        self.clock = clock

    async def __call__(self, messages):
        reply = await super().__call__(messages)
        llm_usage.record(replace(llm_usage.llm_event(reply, latency_ms=5), at=self.clock.now))
        return reply


def install_metered(env, monkeypatch, clock: Clock, n: int) -> MeteredChat:
    chat, _, _ = install_chat(env, monkeypatch, [], chat=MeteredChat([{"answer": "ok"}] * n, clock))
    return chat


@pytest.fixture
def budget(monkeypatch):
    """Trần 0,05 USD / người / ngày, tắt rate limit theo phút để chỉ đo trần ngày. Lúc này: 23:50 giờ VN ngày 03/12."""
    clock = Clock(datetime(2026, 12, 3, 23, 50, tzinfo=ICT).astimezone(UTC))
    monkeypatch.setattr(chat_budget, "clock", clock)
    s = get_settings()
    monkeypatch.setattr(s, "chat_daily_budget_usd", BUDGET)
    monkeypatch.setattr(s, "chat_rate_per_min", 0)
    monkeypatch.setattr(s, "finops_utc_offset_hours", 7)
    with use_ledger(MemoryLedger()) as ledger:
        yield clock, ledger


def spend(ledger: MemoryLedger, at: datetime, username: str | None, cost: float, component: str = "chat") -> None:
    ledger.add(UsageEvent(kind="llm", model="fake", ok=True, component=component, at=at, cost_usd=cost,
                          username=username, request_id=f"seed-{component}-{username}"))


def local(clock: Clock) -> datetime:
    return clock.now.astimezone(ICT)


# ---------------- S85: vượt trần bị chặn, không gọi LLM ----------------
async def test_s85_over_daily_budget_returns_429_without_calling_llm(env, api, monkeypatch, budget):
    clock, ledger = budget
    chat = install_metered(env, monkeypatch, clock, 4)

    # 0 → 0,02 → 0,04: còn dưới trần nên được hỏi; câu thứ 3 bắt đầu ở 0,04 nên được chạy hết (trần mềm, vượt tối đa
    # một câu), tổng 0,06.
    assert (await ask(api, "sre1", "câu 1")).status_code == 200
    status, final, _ = await ask_stream(api, "sre1", "câu 2")  # /chat/stream ghi cùng sổ, cùng trần
    assert status == 200 and final is not None
    assert (await ask(api, "sre1", "câu 3")).status_code == 200
    assert len(chat.calls) == 3
    assert ledger.chat_cost("sre1", clock.now - timedelta(hours=1), clock.now + timedelta(seconds=1)) == \
        pytest.approx(0.06)

    r = await ask(api, "sre1", "câu 4")
    assert r.status_code == 429, r.text
    err = r.json()["error"]
    assert err["code"] == "RATE_LIMITED"
    assert "0,06 / 0,05 USD mỗi người mỗi ngày" in err["message"] and "0 giờ (UTC+7)" in err["message"]
    assert "10 phút" in err["message"]
    assert r.headers["Retry-After"] == "600"  # 23:50 → 0 giờ hôm sau

    s = await api.c["sre1"].post("/api/v1/chat/stream", json={"message": "câu 4"})
    assert s.status_code == 429 and s.json()["error"]["code"] == "RATE_LIMITED"  # chặn trước khi mở stream
    assert len(chat.calls) == 3  # LLM không bị gọi cho câu bị chặn
    assert len(ledger.events(clock.now - timedelta(days=1), clock.now + timedelta(days=1))) == 3  # không tốn thêm


# ---------------- S86: tách theo người, chỉ tính chi phí chat ----------------
async def test_s86_budget_is_per_user_and_counts_only_chat(env, api, monkeypatch, budget):
    clock, ledger = budget
    morning = datetime(2026, 12, 3, 8, 0, tzinfo=ICT)
    spend(ledger, morning, "sre1", 0.05)  # sre1 tiêu hết trần từ sáng
    spend(ledger, morning, None, 5.0, component="rca")  # RCA vượt cả ngân sách ngày toàn hệ thống: không tính
    spend(ledger, morning, "sre2", 1.0, component="other")  # chi phí ngoài chat có tên sre2: không tính
    spend(ledger, morning, "lead1", 0.049)  # sát trần nhưng còn dưới
    chat = install_metered(env, monkeypatch, clock, 3)

    assert (await ask(api, "sre1", "tôi hỏi")).status_code == 429
    assert (await ask(api, "sre2", "tôi hỏi")).status_code == 200  # sre1 hết trần không chặn người khác
    assert (await ask(api, "lead1", "tôi hỏi")).status_code == 200
    assert (await ask(api, "lead1", "hỏi tiếp")).status_code == 429  # lead1 giờ 0,069 ≥ 0,05
    assert len(chat.calls) == 2

    monkeypatch.setattr(get_settings(), "chat_daily_budget_usd", 0)  # 0 = tắt
    assert (await ask(api, "sre1", "khi tắt")).status_code == 200
    assert len(chat.calls) == 3


# ---------------- S87: qua ngày mới (giờ địa phương) được hỏi lại ----------------
async def test_s87_new_local_day_resets_budget(env, api, monkeypatch, budget):
    clock, ledger = budget
    spend(ledger, datetime(2026, 12, 3, 0, 0, tzinfo=ICT), "sre1", 0.03)  # 0 giờ VN: tính vào hôm nay
    spend(ledger, datetime(2026, 12, 2, 23, 59, 59, tzinfo=ICT), "sre1", 1.0)  # hôm qua: không tính
    chat = install_metered(env, monkeypatch, clock, 2)

    assert (await ask(api, "sre1", "câu 1")).status_code == 200  # 0,03 < 0,05 → hỏi được, lên 0,05
    clock.now = datetime(2026, 12, 3, 23, 59, 59, tzinfo=ICT).astimezone(UTC)
    r = await ask(api, "sre1", "câu 2")
    assert r.status_code == 429 and r.headers["Retry-After"] == "1"

    # 0 giờ VN ngày 04/12 = 17:00 UTC ngày 03/12: vẫn cùng ngày UTC nhưng đã sang ngày mới theo giờ địa phương.
    clock.now = datetime(2026, 12, 4, 0, 0, tzinfo=ICT).astimezone(UTC)
    assert clock.now.date() == datetime(2026, 12, 3).date()
    assert (await ask(api, "sre1", "câu 2")).status_code == 200
    assert len(chat.calls) == 2
