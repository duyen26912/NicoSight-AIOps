// G5-25: logic thuần của bước xác minh Cloudflare Turnstile trên trang login (widget ở turnstile-widget.tsx).
import type { TurnstileInfo } from "@/lib/types";

import type { LoginErrors } from "./login-errors";

/** Phải khớp `ACTION` ở src/services/turnstile.py (backend từ chối token có action khác). */
export const TURNSTILE_ACTION = "login";

export const CAPTCHA_PENDING = "Đang xác minh bạn không phải bot, đợi vài giây rồi thử lại.";
export const CAPTCHA_BROKEN =
  "Không tải được bước xác minh chống bot (Cloudflare Turnstile). Tải lại trang hoặc tắt chặn script rồi thử lại.";
export const CAPTCHA_FAILED = "Xác minh chống bot không thành công. Làm lại bước xác minh rồi đăng nhập.";

/** Site key khi trang cần widget; null khi tắt, chưa biết hoặc dữ liệu lạ. */
export function turnstileSiteKey(info: TurnstileInfo | null | undefined): string | null {
  if (!info?.enabled || typeof info.site_key !== "string" || !info.site_key.trim()) return null;
  return info.site_key;
}

/** Lỗi chặn gửi form khi widget bật mà chưa có token; null = gửi được. Thiếu token thì backend chắc chắn từ chối. */
export function captchaBlock(siteKey: string | null, token: string | null, widgetBroken: boolean): LoginErrors | null {
  if (!siteKey || token) return null;
  return { banner: widgetBroken ? CAPTCHA_BROKEN : CAPTCHA_PENDING };
}
