// Card "Đề xuất chờ phê duyệt" (Team Lead): mỗi đề xuất pending một dòng, gần hết hạn lên đầu.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Incident, IncidentDetail, Proposal } from "@/lib/types";

import { approvalRows } from "./panels";

const detail = mocks.incidentById["inc-7f3a9c21d0"] as IncidentDetail;
const inc = detail as unknown as Incident;
const pending = detail.proposals.find((p) => p.status === "pending") as Proposal;

describe("approvalRows", () => {
  it("one row per pending proposal, with requester and deadline", () => {
    const rows = approvalRows([inc], { [inc.id]: detail });
    expect(rows).toHaveLength(1);
    expect(rows[0].proposal?.id).toBe(pending.id);
    expect(rows[0].proposal?.requester).toBe("sre1");
    expect(rows[0].expiresAt).toBe(Date.parse(pending.expires_at!));
  });

  it("keeps the incident visible while its detail is not loaded", () => {
    expect(approvalRows([inc], {})).toEqual([{ inc, proposal: null, expiresAt: null }]);
  });

  it("sorts by nearest deadline; unknown deadlines last", () => {
    const later: Proposal = { ...pending, id: "p_later", expires_at: "2099-01-01T00:00:00Z" };
    const sooner: Proposal = { ...pending, id: "p_sooner", expires_at: "2000-01-01T00:00:00Z" };
    const other = { ...inc, id: "inc-other" } as Incident;
    const rows = approvalRows([other, inc], { [inc.id]: { ...detail, proposals: [later, sooner] } });
    expect(rows.map((r) => r.proposal?.id ?? r.inc.id)).toEqual(["p_sooner", "p_later", "inc-other"]);
  });
});
