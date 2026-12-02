import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";

import { demoAccounts, demoButtonLabel, demoLoginTurnedOff, demoUntilNote } from "./demo-login";

const BEFORE = Date.parse("2026-12-18T10:00:00Z");
const AFTER = Date.parse("2026-12-19T00:00:00Z");

describe("demo login", () => {
  it("shows the three accounts in backend order while enabled", () => {
    expect(demoAccounts(mocks.demoLogin.enabled, BEFORE).map((u) => u.username)).toEqual(["sre1", "sre2", "lead1"]);
  });

  it("hides the block when disabled, missing, malformed or already past until", () => {
    expect(demoAccounts(mocks.demoLogin.disabled, BEFORE)).toEqual([]);
    expect(demoAccounts(null, BEFORE)).toEqual([]);
    expect(demoAccounts({ ...mocks.demoLogin.enabled, until: null }, BEFORE)).toEqual([]);
    expect(demoAccounts({ ...mocks.demoLogin.enabled, until: "x" }, BEFORE)).toEqual([]);
    expect(demoAccounts(mocks.demoLogin.enabled, AFTER)).toEqual([]);
  });

  it("labels each button with name and role", () => {
    expect(mocks.demoLogin.enabled.accounts.map(demoButtonLabel)).toEqual(["SRE 1 · SRE", "SRE 2 · SRE", "Team Lead"]);
  });

  it("writes the auto-off time in the viewer's time zone", () => {
    expect(demoUntilNote("2026-12-18T16:59:00Z", "Asia/Ho_Chi_Minh")).toBe("Chế độ demo, tự tắt lúc 18/12 23:59.");
    expect(demoUntilNote(null)).toBeNull();
  });

  it("treats only 404 as 'feature turned off'", () => {
    expect(demoLoginTurnedOff(new ApiError(404, "NOT_FOUND", "x"))).toBe(true);
    expect(demoLoginTurnedOff(new ApiError(401, "INVALID_CREDENTIALS", "x"))).toBe(false);
    expect(demoLoginTurnedOff(new TypeError("fetch failed"))).toBe(false);
  });
});
