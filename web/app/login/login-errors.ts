// Lỗi đăng nhập hiển thị: đỏ trên ô nhập kèm câu ngay dưới ô, hoặc một khung chung khi lỗi không thuộc ô nào.
import { ApiError } from "@/lib/api";

import { CAPTCHA_FAILED } from "./turnstile";

/** Chuỗi rỗng = ô bị tô đỏ nhưng không có câu riêng; undefined = ô không lỗi. */
export interface LoginErrors {
  username?: string;
  password?: string;
  /** Lỗi không gắn với ô nào (backend lỗi, mất kết nối). */
  banner?: string;
}

export const MISSING_USERNAME = "Nhập email hoặc tên đăng nhập.";
export const MISSING_PASSWORD = "Nhập mật khẩu.";
export const INVALID_CREDENTIALS = "Sai tên đăng nhập hoặc mật khẩu.";

/** Kiểm tra trước khi gọi backend. Trả {} khi hợp lệ. */
export function validateLogin(username: string, password: string): LoginErrors {
  const errors: LoginErrors = {};
  if (!username.trim()) errors.username = MISSING_USERNAME;
  if (!password) errors.password = MISSING_PASSWORD;
  return errors;
}

/** Lỗi từ backend: sai tài khoản tô đỏ cả hai ô (câu nằm dưới ô mật khẩu), còn lại hiện ở khung chung. */
export function loginFailure(e: unknown): LoginErrors {
  if (e instanceof ApiError) {
    if (e.code === "INVALID_CREDENTIALS") return { username: "", password: INVALID_CREDENTIALS };
    if (e.code === "CAPTCHA_FAILED") return { banner: CAPTCHA_FAILED }; // G5-25
    if (e.code === "VALIDATION_ERROR") return { banner: "Nhập tên đăng nhập và mật khẩu." };
    if (e.status >= 500) return { banner: "Backend đang lỗi hoặc chưa chạy. Thử lại sau." };
    return { banner: e.message };
  }
  return { banner: "Không kết nối được backend." };
}

export const hasLoginErrors = (e: LoginErrors): boolean =>
  e.username !== undefined || e.password !== undefined || e.banner !== undefined;
