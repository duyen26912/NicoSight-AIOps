import { describe, expect, it } from "vitest";

import { commanderView, submitCommanderHint } from "./commander";

const sre1 = { username: "sre1", role: "sre" as const };
const sre2 = { username: "sre2", role: "sre" as const };
const lead1 = { username: "lead1", role: "lead" as const };

describe("commanderView (G5-21)", () => {
  it("SRE nhận được khi chưa có IC; Team Lead không nhận, chỉ giao", () => {
    expect(commanderView({ commander: null }, sre1)).toMatchObject({ canClaim: true, canTransfer: false, isMe: false });
    expect(commanderView({ commander: null }, lead1)).toMatchObject({ canClaim: false, canTransfer: true });
  });

  it("IC hiện tại chuyển được, SRE khác không; người nhận không gồm IC hiện tại", () => {
    expect(commanderView({ commander: "sre1" }, sre1)).toMatchObject({ canClaim: false, canTransfer: true, isMe: true, targets: ["sre2"] });
    expect(commanderView({ commander: "sre1" }, sre2)).toMatchObject({ canClaim: false, canTransfer: false });
    expect(commanderView({ commander: "sre1" }, null)).toMatchObject({ canClaim: false, canTransfer: false });
  });
});

describe("submitCommanderHint (G5-21)", () => {
  it("chưa có IC → báo sẽ tự nhận; IC khác → chặn; chính IC / Team Lead → không gợi ý", () => {
    expect(submitCommanderHint({ commander: null }, sre1)).toMatchObject({ blocked: false });
    expect(submitCommanderHint({ commander: "sre2" }, sre1)).toMatchObject({ blocked: true });
    expect(submitCommanderHint({ commander: "sre1" }, sre1)).toBeNull();
    expect(submitCommanderHint({ commander: null }, lead1)).toBeNull();
  });
});
