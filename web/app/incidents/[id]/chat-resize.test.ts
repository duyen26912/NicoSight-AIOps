import { describe, expect, it } from "vitest";

import { CHAT_MIN_WIDTH, clampChatWidth } from "./chat-resize";

describe("clampChatWidth", () => {
  it("kẹp trong [320, min(60% cửa sổ, cửa sổ − 480)]", () => {
    expect(clampChatWidth(100, 1600)).toBe(CHAT_MIN_WIDTH);
    expect(clampChatWidth(500.4, 1600)).toBe(500);
    expect(clampChatWidth(2000, 1600)).toBe(960); // 60%
    expect(clampChatWidth(2000, 1000)).toBe(520); // chừa 480 cho nội dung chính
    expect(clampChatWidth(2000, 600)).toBe(CHAT_MIN_WIDTH); // cửa sổ rất hẹp: không dưới tối thiểu
  });
});
