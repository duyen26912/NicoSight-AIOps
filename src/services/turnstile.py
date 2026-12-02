"""G5-25: Cloudflare Turnstile cho trang đăng nhập (chống bot dò mật khẩu trên production).

- Bật khi có cả `TURNSTILE_SITE_KEY` và `TURNSTILE_SECRET_KEY`; thiếu một = tắt (testing, dev, bench).
- Token hợp lệ khi siteverify trả `success`, `action == "login"` và `hostname` thuộc `TURNSTILE_HOSTNAMES` (nếu đặt).
- Thiếu token / token sai → FAILED (người gọi trả 401 CAPTCHA_FAILED).
- Cloudflare không trả lời được (timeout, lỗi mạng, HTTP ≠ 200, JSON hỏng, `internal-error`) → UNAVAILABLE: người gọi
  CHO QUA (fail-open, quyết định 02/12) và audit ghi `captcha: "unavailable"`. Thiếu token thì không fail-open,
  nếu không bot chỉ cần bỏ trường token.

Gọi đồng bộ (httpx.Client): route login là `def`, chạy trong threadpool như argon2.
"""

from __future__ import annotations

import logging
from enum import StrEnum

import httpx

from src.config import Settings, get_settings

logger = logging.getLogger("itops.services.turnstile")

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
ACTION = "login"
# Cloudflare: token dài tối đa 2048 ký tự.
MAX_TOKEN_LENGTH = 2048


class Verdict(StrEnum):
    OK = "ok"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


def enabled(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(settings.turnstile_site_key.strip() and settings.turnstile_secret_key.strip())


def site_key(settings: Settings | None = None) -> str | None:
    settings = settings or get_settings()
    return settings.turnstile_site_key.strip() if enabled(settings) else None


def _hostnames(settings: Settings) -> frozenset[str]:
    return frozenset(h.strip().lower() for h in settings.turnstile_hostnames.split(",") if h.strip())


def verify(
    token: str | None,
    remote_ip: str | None = None,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
) -> Verdict:
    """Kiểm token với siteverify. Chỉ gọi khi `enabled()`."""
    settings = settings or get_settings()
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return Verdict.FAILED
    form = {"secret": settings.turnstile_secret_key.strip(), "response": token}
    if remote_ip:
        form["remoteip"] = remote_ip
    try:
        if client is None:
            with httpx.Client(timeout=settings.turnstile_timeout_seconds) as c:
                r = c.post(SITEVERIFY_URL, data=form)
        else:
            r = client.post(SITEVERIFY_URL, data=form, timeout=settings.turnstile_timeout_seconds)
        r.raise_for_status()
        body = r.json()
    except (httpx.HTTPError, ValueError) as e:
        logger.warning("Turnstile siteverify không trả lời được (%s): cho qua (fail-open)", type(e).__name__)
        return Verdict.UNAVAILABLE
    if not isinstance(body, dict):
        logger.warning("Turnstile siteverify trả dữ liệu lạ: cho qua (fail-open)")
        return Verdict.UNAVAILABLE

    codes = body.get("error-codes") or []
    if body.get("success") is not True:
        if "internal-error" in codes:
            logger.warning("Turnstile siteverify internal-error: cho qua (fail-open)")
            return Verdict.UNAVAILABLE
        if {"missing-input-secret", "invalid-input-secret"} & set(codes):
            # Lỗi cấu hình của mình, không phải của người dùng: không khoá mọi người ngoài dashboard.
            logger.error("TURNSTILE_SECRET_KEY bị Cloudflare từ chối (%s): cho qua (fail-open)", ",".join(codes))
            return Verdict.UNAVAILABLE
        logger.info("Turnstile từ chối token: %s", ",".join(map(str, codes)) or "không rõ")
        return Verdict.FAILED
    # Cặp key thử của Cloudflare (máy dev) trả success nhưng không có `action`: chỉ bỏ kiểm action trong trường hợp đó.
    # Secret thử do backend đặt, người ngoài không chọn được, nên production (key thật) luôn kiểm action.
    testing_key = isinstance(body.get("metadata"), dict) and body["metadata"].get("result_with_testing_key") is True
    if body.get("action") != ACTION and not testing_key:
        logger.info("Turnstile token sai action: %r", body.get("action"))
        return Verdict.FAILED
    allowed = _hostnames(settings)
    if allowed and str(body.get("hostname", "")).lower() not in allowed:
        logger.info("Turnstile token sai hostname: %r", body.get("hostname"))
        return Verdict.FAILED
    return Verdict.OK
