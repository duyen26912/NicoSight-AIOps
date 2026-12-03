"""RateLimiter của agent chat (G5-11): cửa sổ trượt 60 giây theo người. HTTP thật ở Track B nhóm Q (S83, S84)."""

from __future__ import annotations

import pytest

from src.api.errors import ApiError
from src.api.rate_limit import RateLimiter, chat_limiter, enforce_chat_rate


class Clock:
    def __init__(self, now: float = 100.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_sliding_window_allows_limit_then_waits_for_oldest_hit():
    clock = Clock()
    rl = RateLimiter(clock=clock)
    assert [rl.acquire("u", 2) for _ in range(2)] == [0.0, 0.0]
    clock.now += 20
    assert rl.acquire("u", 2) == pytest.approx(40.0)  # lượt đầu (t=100) ra khỏi cửa sổ lúc t=160
    clock.now += 40
    assert rl.acquire("u", 2) == 0.0


def test_blocked_attempts_are_not_counted():
    clock = Clock()
    rl = RateLimiter(clock=clock)
    rl.acquire("u", 1)
    for _ in range(5):
        clock.now += 1
        assert rl.acquire("u", 1) > 0
    clock.now = 160.0
    assert rl.acquire("u", 1) == 0.0  # 5 lần bị chặn không kéo dài thời gian chờ


def test_keys_are_independent_and_zero_limit_disables():
    rl = RateLimiter(clock=Clock())
    assert rl.acquire("a", 1) == 0.0 and rl.acquire("a", 1) > 0
    assert rl.acquire("b", 1) == 0.0
    assert all(rl.acquire("a", 0) == 0.0 for _ in range(100))


def test_idle_keys_are_pruned():
    clock = Clock()
    rl = RateLimiter(clock=clock)
    for i in range(50):
        rl.acquire(f"user{i}", 5)
    clock.now += 61
    rl.acquire("other", 5)
    assert set(rl._hits) == {"other"}


def test_enforce_raises_429_rate_limited_with_retry_after(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(chat_limiter, "_clock", clock)
    enforce_chat_rate("sre1", 1)
    clock.now += 0.4
    with pytest.raises(ApiError) as excinfo:
        enforce_chat_rate("sre1", 1)
    err = excinfo.value
    assert (err.status_code, err.code) == (429, "RATE_LIMITED")
    assert err.headers == {"Retry-After": "60"}  # 59,6 giây làm tròn lên
