// Spec F7: banner lỗi hiện mã + thông điệp đọc được từ {"error":{code,message}}; không lặp "HTTP 500" khi không có body.
import { describe, expect, it } from "vitest";

import { errorCode, errorMessage } from "@/components/states/error-state";
import { ApiError } from "@/lib/api";

describe("errorCode / errorMessage", () => {
  it("backend error body: code + HTTP status, backend message", () => {
    const e = new ApiError(404, "NOT_FOUND", "incident không tồn tại");
    expect(errorCode(e)).toBe("NOT_FOUND · HTTP 404");
    expect(errorMessage(e)).toBe("incident không tồn tại");
  });

  it("bare HTTP 5xx (backend down behind the Next proxy): status once, readable message", () => {
    const e = new ApiError(500, "HTTP_500", "HTTP 500");
    expect(errorCode(e)).toBe("HTTP 500");
    expect(errorMessage(e)).toBe("backend không phản hồi hoặc gặp lỗi máy chủ");
  });

  it("bare HTTP 4xx", () => {
    expect(errorMessage(new ApiError(403, "HTTP_403", "HTTP 403"))).toBe("yêu cầu bị từ chối");
  });

  it("client-side network error has no HTTP status", () => {
    const e = new ApiError(0, "NETWORK_ERROR", "Không kết nối được backend");
    expect(errorCode(e)).toBe("NETWORK_ERROR");
    expect(errorMessage(e)).toBe("Không kết nối được backend");
  });
});
