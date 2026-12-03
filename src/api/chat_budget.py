"""Trần chi phí chat theo ngày mỗi người (G5-15, PRD E.8 / E.9): hết `CHAT_DAILY_BUDGET_USD` → 429 RATE_LIMITED.

Phần thứ hai của guardrail chống lạm dụng chi phí (phần thứ nhất: rate limit theo phút, `rate_limit.py`, G5-11).
Rate limit chặn hỏi dồn dập; trần ngày chặn tổng chi tiêu của một tài khoản (10 câu / phút × 0,05 USD vẫn là 30 USD /
giờ nếu không có trần ngày).

- Nguồn số: sổ chi phí `llm_usage` (G5-02), cộng `cost_usd` của component `chat` của người hỏi từ 0 giờ địa phương
  hôm nay (`FINOPS_UTC_OFFSET_HOURS`, mặc định UTC+7, cùng "ngày" với trang FinOps). Không cache: số vừa ghi ở câu trước
  được tính ngay ở câu sau.
- Kiểm TRƯỚC khi gọi LLM, ở đầu `/chat` và `/chat/stream` (sau rate limit, trước tra incident). Đã tiêu >= trần → 429
  `RATE_LIMITED`, thông điệp ghi số đã tiêu, trần ngày, giờ mở lại; `Retry-After` = số giây tới 0 giờ hôm sau.
- Trần mềm: chi phí chỉ biết sau khi câu hỏi chạy xong, nên câu cuối được phép bắt đầu khi còn dưới trần có thể vượt
  tối đa `CHAT_BUDGET_USD` (trần mỗi câu); hỏi song song thêm tối đa vài câu (rate limit giới hạn số câu).
- Không áp dụng cho RCA: pipeline chẩn đoán không đi qua đây và giữ trần 1 USD / incident (vượt → Uncertain).
- Không đọc được sổ (Postgres lỗi) → cho qua và log warning: trần mỗi câu + rate limit vẫn giới hạn chi tiêu, không
  để một sự cố DB làm tắt trợ lý AI.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime

from src.api.errors import ApiError
from src.config import Settings, get_settings
from src.services import llm_usage

logger = logging.getLogger("itops.chat_budget")

clock: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731 — test thay bằng đồng hồ giả


def _usd(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def enforce_chat_daily_budget(username: str, settings: Settings | None = None) -> None:
    """Raise 429 RATE_LIMITED (kèm `Retry-After`) khi `username` đã tiêu hết trần chi phí chat hôm nay."""
    s = settings or get_settings()
    budget = s.chat_daily_budget_usd
    if budget <= 0:
        return
    now = clock()
    try:
        spent, reset_at = llm_usage.chat_cost_today(username, now=now, settings=s)
    except Exception as exc:  # sổ chi phí lỗi không được tắt trợ lý AI
        logger.warning("Không đọc được chi phí chat hôm nay của %s (%s): %s — cho qua", username,
                       type(exc).__name__, exc)
        return
    if spent < budget:
        return
    seconds = max(1, math.ceil((reset_at - now).total_seconds()))
    hours, minutes = divmod(math.ceil(seconds / 60), 60)
    offset = s.finops_utc_offset_hours
    logger.warning("chat daily budget: %s đã tiêu %.4f / %.2f USD hôm nay", username, spent, budget)
    err = ApiError(
        429, "RATE_LIMITED",
        f"Bạn đã dùng hết trần chi phí trợ lý AI hôm nay ({_usd(spent)} / {_usd(budget)} USD mỗi người mỗi ngày). "
        f"Hỏi lại sau 0 giờ (UTC{offset:+d}), còn khoảng {hours} giờ {minutes} phút.",
    )
    err.headers = {"Retry-After": str(seconds)}
    raise err
