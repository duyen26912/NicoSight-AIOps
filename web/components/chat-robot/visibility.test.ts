import { describe, expect, it } from "vitest";

import { showChatRobot } from "./visibility";

describe("showChatRobot", () => {
  it("hiện ở các trang app thường", () => {
    for (const p of ["/dashboard", "/incidents", "/incidents/", "/approvals", "/settings", "/finops"]) {
      expect(showChatRobot(p)).toBe(true);
    }
  });

  it("ẩn ở trang Trợ lý AI và chi tiết incident", () => {
    for (const p of ["/agent", "/agent/", "/incidents/INC-001", "/incidents/INC-001/"]) {
      expect(showChatRobot(p)).toBe(false);
    }
  });
});
