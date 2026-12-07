import { describe, expect, it } from "vitest";

import { commanderOpen, commanderView } from "./commander";

const sre1 = { username: "sre1", role: "sre" as const };
const sre2 = { username: "sre2", role: "sre" as const };
const lead1 = { username: "lead1", role: "lead" as const };

describe("commanderView (G5-21)", () => {
  it("SRE nhận được khi chưa có IC; Team Lead không nhận, chỉ giao", () => {
    expect(commanderView({ commander: null, status: "new" }, sre1)).toMatchObject({ canClaim: true, canTransfer: false, isMe: false });
    expect(commanderView({ commander: null, status: "new" }, lead1)).toMatchObject({ canClaim: false, canTransfer: true });
  });

  it("IC hiện tại chuyển được, SRE khác không; người nhận không gồm IC hiện tại", () => {
    expect(commanderView({ commander: "sre1", status: "new" }, sre1)).toMatchObject({ canClaim: false, canTransfer: true, isMe: true, targets: ["sre2"] });
    expect(commanderView({ commander: "sre1", status: "new" }, sre2)).toMatchObject({ canClaim: false, canTransfer: false });
    expect(commanderView({ commander: "sre1", status: "new" }, null)).toMatchObject({ canClaim: false, canTransfer: false });
  });
});

describe("IC khi incident đã xử lý xong (v2.41)", () => {
  it("resolved: không nhận, không chuyển / giao, kể cả IC hiện tại và Team Lead", () => {
    expect(commanderOpen({ status: "resolved" })).toBe(false);
    expect(commanderView({ commander: null, status: "resolved" }, sre1)).toMatchObject({ canClaim: false, canTransfer: false });
    expect(commanderView({ commander: null, status: "resolved" }, lead1)).toMatchObject({ canTransfer: false });
    expect(commanderView({ commander: "sre1", status: "resolved" }, sre1)).toMatchObject({ canTransfer: false, isMe: true });
  });

  it("rejected / expired / failed vẫn mở: còn nhận / giao IC được", () => {
    for (const status of ["rejected", "expired", "failed"] as const) {
      expect(commanderOpen({ status })).toBe(true);
      expect(commanderView({ commander: null, status }, sre1).canClaim).toBe(true);
    }
  });
});
