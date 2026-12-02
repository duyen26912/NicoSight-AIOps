import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";

import { hasLoginErrors, loginFailure, MISSING_PASSWORD, MISSING_USERNAME, validateLogin } from "./login-errors";

describe("login errors", () => {
  it("flags each empty field with its own message", () => {
    expect(validateLogin("", "")).toEqual({ username: MISSING_USERNAME, password: MISSING_PASSWORD });
    expect(validateLogin("   ", "x")).toEqual({ username: MISSING_USERNAME });
    expect(validateLogin("lead1", "")).toEqual({ password: MISSING_PASSWORD });
    expect(hasLoginErrors(validateLogin("lead1", "x"))).toBe(false);
  });

  it("wrong credentials turn both fields red, message under the password", () => {
    const e = loginFailure(new ApiError(401, "INVALID_CREDENTIALS", "Sai"));
    expect(e).toEqual({ username: "", password: "Sai tên đăng nhập hoặc mật khẩu." });
    expect(hasLoginErrors(e)).toBe(true);
  });

  it("backend and network failures use the shared banner, not the fields", () => {
    expect(loginFailure(new ApiError(500, "HTTP_500", "x")).banner).toMatch(/Backend/);
    expect(loginFailure(new TypeError("fetch failed")).banner).toBe("Không kết nối được backend.");
    expect(loginFailure(new ApiError(429, "RATE_LIMITED", "Quá nhiều lần thử")).banner).toBe("Quá nhiều lần thử");
    expect(loginFailure(new ApiError(500, "HTTP_500", "x")).username).toBeUndefined();
  });
});
