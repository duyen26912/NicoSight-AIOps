"""Rate limit mỗi người cho agent chat (G5-11): `CHAT_RATE_PER_MIN` câu hỏi / 60 giây, vượt → 429 RATE_LIMITED.

Vì sao: mỗi câu hỏi tốn tới `CHAT_BUDGET_USD` (0,05 USD) và tối đa 90 giây model + telemetry; không giới hạn thì một
tài khoản (hoặc một tab bị kẹt vòng gửi lại) tiêu không giới hạn. Trần chi phí theo ngày: `chat_budget.py` (G5-15),
kiểm ngay sau rate limit (câu bị trần ngày chặn vẫn tính một lượt ở đây; không ảnh hưởng vì đằng nào cũng hết lượt
tới hôm sau).

- Cửa sổ trượt 60 giây theo `username` (không theo IP: sau proxy / Cloudflare nhiều người chung IP). `/chat` và
  `/chat/stream` dùng chung một bộ đếm.
- Kiểm ở đầu route, sau xác thực: 401 / 422 không tốn lượt; request bị 429 cũng không tốn lượt (không đẩy mốc mở lại
  ra xa khi người dùng bấm gửi liên tục).
- Trong bộ nhớ tiến trình là đủ: backend chạy `replicas: 1`; restart thì bộ đếm về 0 (chấp nhận được).
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from src.api.errors import ApiError

WINDOW_S = 60.0


class RateLimiter:
    """Tối đa `limit` lượt mỗi khoá trong `window_s` giây (cửa sổ trượt). `limit` <= 0 = tắt."""

    def __init__(self, window_s: float = WINDOW_S, clock: Callable[[], float] = time.monotonic):
        self.window_s = window_s
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str, limit: int) -> float:
        """Ghi một lượt và trả 0 nếu còn lượt; hết lượt thì KHÔNG ghi, trả số giây phải chờ (> 0)."""
        if limit <= 0:
            return 0.0
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window_s:
                hits.popleft()
            if len(hits) >= limit:
                return max(hits[0] + self.window_s - now, 0.001)
            hits.append(now)
            self._prune(now)
            return 0.0

    def _prune(self, now: float) -> None:
        """Bỏ khoá không còn lượt nào trong cửa sổ (không phình bộ nhớ theo số người từng hỏi)."""
        stale = [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window_s]
        for k in stale:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


chat_limiter = RateLimiter()


def enforce_chat_rate(username: str, limit: int) -> None:
    """Raise 429 RATE_LIMITED (kèm `Retry-After`) khi `username` đã hỏi đủ `limit` câu trong 60 giây gần nhất."""
    wait = chat_limiter.acquire(username, limit)
    if wait <= 0:
        return
    seconds = max(1, math.ceil(wait))
    err = ApiError(429, "RATE_LIMITED", f"Tối đa {limit} câu hỏi mỗi phút, thử lại sau {seconds} giây")
    err.headers = {"Retry-After": str(seconds)}
    raise err
