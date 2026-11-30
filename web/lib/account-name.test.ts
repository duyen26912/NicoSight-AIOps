import { describe, expect, it } from "vitest";

import { accountName } from "./account-name";

describe("accountName", () => {
  it.each([
    ["lead1", "Team Lead", "Lead1"],
    ["sre1", "SRE 1", "SRE1"],
    ["sre2", "", "SRE2"],
  ])("tên mặc định: %s (%s) → %s", (username, display_name, expected) => {
    expect(accountName({ username, display_name })).toBe(expected);
  });

  it("có tên thật thì hiện tên thật", () => {
    expect(accountName({ username: "sre1", display_name: "Nguyễn Văn A" })).toBe("Nguyễn Văn A");
  });
});
