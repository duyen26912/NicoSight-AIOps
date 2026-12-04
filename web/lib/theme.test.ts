import { describe, expect, it } from "vitest";

import { parseAccent, parseMode, resolveDark } from "./theme";

describe("lựa chọn giao diện", () => {
  it("chế độ lạ hoặc chưa lưu thì dùng sáng", () => {
    expect(parseMode(null)).toBe("light");
    expect(parseMode("abc")).toBe("light");
    expect(parseMode("dark")).toBe("dark");
    expect(parseMode("system")).toBe("system");
  });

  it("màu lạ hoặc chưa lưu thì dùng xanh", () => {
    expect(parseAccent(null)).toBe("blue");
    expect(parseAccent("purple")).toBe("blue");
    expect(parseAccent("black")).toBe("black");
    expect(parseAccent("orange")).toBe("orange");
  });

  it("chế độ hệ thống đi theo hệ điều hành, còn lại giữ lựa chọn", () => {
    expect(resolveDark("system", true)).toBe(true);
    expect(resolveDark("system", false)).toBe(false);
    expect(resolveDark("light", true)).toBe(false);
    expect(resolveDark("dark", false)).toBe(true);
  });
});
