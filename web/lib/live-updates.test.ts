import { describe, expect, it } from "vitest";

import { updateModeLabel } from "./live-updates";

describe("updateModeLabel", () => {
  it("đang cập nhật: nêu đúng chu kỳ thực tế", () => {
    expect(updateModeLabel(30_000, false)).toBe("Đang cập nhật, mỗi 30s");
    expect(updateModeLabel(5_000, false)).toBe("Đang cập nhật, mỗi 5s");
  });

  it("tạm dừng thì báo tạm dừng, kể cả khi dùng dữ liệu mẫu", () => {
    expect(updateModeLabel(null, false)).toBe("Đã tạm dừng");
    expect(updateModeLabel(null, true)).toBe("Đã tạm dừng");
  });

  it("dữ liệu mẫu đang chạy", () => {
    expect(updateModeLabel(15_000, true)).toBe("Dữ liệu mẫu (mock)");
  });
});
