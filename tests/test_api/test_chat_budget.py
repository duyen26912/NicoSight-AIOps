"""Trần chi phí chat theo ngày (G5-15, `src/api/chat_budget.py`). HTTP thật ở Track B nhóm R (S85–S87)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from src.api import chat_budget
from src.api.errors import ApiError
from src.config import Settings
from src.services.llm_usage import MemoryLedger, UsageEvent, use_ledger

NOW = datetime(2026, 12, 3, 9, 30, tzinfo=UTC)  # 16:30 giờ VN, còn 7 giờ 30 phút tới 0 giờ


def settings(budget: float = 0.5, **kw) -> Settings:
    return Settings(_env_file=None, chat_daily_budget_usd=budget, **kw)


@pytest.fixture
def ledger(monkeypatch):
    monkeypatch.setattr(chat_budget, "clock", lambda: NOW)
    with use_ledger(MemoryLedger()) as led:
        yield led


def chat(led: MemoryLedger, user: str, cost: float) -> None:
    led.add(UsageEvent(kind="llm", model="fake", ok=True, component="chat", username=user, cost_usd=cost, at=NOW))


def test_under_budget_passes(ledger):
    chat(ledger, "sre1", 0.499)
    chat_budget.enforce_chat_daily_budget("sre1", settings())


def test_at_budget_raises_429_with_daily_limit_and_retry_after(ledger):
    chat(ledger, "sre1", 0.3)
    chat(ledger, "sre1", 0.2)
    with pytest.raises(ApiError) as excinfo:
        chat_budget.enforce_chat_daily_budget("sre1", settings())
    err = excinfo.value
    assert (err.status_code, err.code) == (429, "RATE_LIMITED")
    assert err.detail == ("Bạn đã dùng hết trần chi phí trợ lý AI hôm nay (0,50 / 0,50 USD mỗi người mỗi ngày). "
                          "Hỏi lại sau 0 giờ (UTC+7), còn khoảng 7 giờ 30 phút.")
    assert err.headers == {"Retry-After": str(int(timedelta(hours=7, minutes=30).total_seconds()))}


def test_zero_disables_without_reading_ledger(monkeypatch):
    class Boom:
        def chat_cost(self, *a):
            raise AssertionError("không được đọc sổ khi tắt")

    with use_ledger(Boom()):
        chat_budget.enforce_chat_daily_budget("sre1", settings(budget=0))


def test_ledger_error_lets_question_through_and_warns(monkeypatch, caplog):
    class Broken:
        def chat_cost(self, *a):
            raise ConnectionError("db down")

    monkeypatch.setattr(chat_budget, "clock", lambda: NOW)
    with use_ledger(Broken()), caplog.at_level(logging.WARNING, logger="itops.chat_budget"):
        chat_budget.enforce_chat_daily_budget("sre1", settings())
    assert any("ConnectionError" in r.getMessage() for r in caplog.records)
