import { describe, expect, it } from "vitest";

import { decide } from "./sim";

describe("mô phỏng phê duyệt theo SoD", () => {
  it("người gửi không tự duyệt được (SoD kiểm trước vai trò)", () => {
    expect(decide("sre1")).toMatchObject({ ok: false, status: 403, code: "SELF_APPROVAL_FORBIDDEN" });
  });

  it("SRE khác cũng không duyệt được", () => {
    expect(decide("sre2")).toMatchObject({ ok: false, status: 403, code: "ROLE_FORBIDDEN" });
  });

  it("Team Lead khác người gửi thì duyệt được", () => {
    expect(decide("lead1")).toMatchObject({ ok: true, code: "APPROVED" });
    expect(decide("lead1", "lead1").code).toBe("SELF_APPROVAL_FORBIDDEN");
  });
});
