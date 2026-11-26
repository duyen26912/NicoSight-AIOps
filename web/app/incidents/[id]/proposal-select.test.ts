// Nhiều đề xuất chờ duyệt trên một incident (probe 2): mỗi cái một khối, gần hết hạn trước; status incident không quyết định.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentDetail, Proposal } from "@/lib/types";

import { mainProposal, primaryProposals } from "./proposal-select";

const inc = mocks.incidentById["inc-7f3a9c21d0"];
const base = inc.proposals[0] as Proposal;
const mk = (id: string, over: Partial<Proposal>): Proposal => ({ ...base, id, ...over });

describe("primaryProposals", () => {
  it("2 pending → 2 blocks, the one expiring first on top", () => {
    const a = mk("p_a", { status: "pending", expires_at: "2026-11-20T02:14:00Z" });
    const b = mk("p_b", { status: "pending", expires_at: "2026-11-20T02:05:00Z" });
    const d: IncidentDetail = { ...inc, proposals: [a, b] };
    expect(primaryProposals(d).map((p) => p.id)).toEqual(["p_b", "p_a"]);
  });

  it("incident status 'rejected' while another proposal is still pending → the pending one is still shown", () => {
    const rejected = mk("p_r", { status: "rejected" });
    const pending = mk("p_p", { status: "pending" });
    const d: IncidentDetail = { ...inc, status: "rejected", proposals: [rejected, pending] };
    expect(primaryProposals(d).map((p) => p.id)).toEqual(["p_p"]);
  });

  it("pending wins over a newer draft (header acts on what needs a decision)", () => {
    const draft = mk("p_d", { status: "draft" });
    const pending = mk("p_p", { status: "pending" });
    const d: IncidentDetail = { ...inc, proposals: [draft, pending] };
    expect(primaryProposals(d).map((p) => p.id)).toEqual(["p_p"]);
    expect(mainProposal(d)?.id).toBe("p_d"); // main alone would have picked the draft
  });

  it("no pending → the main proposal; none at all → empty", () => {
    const done = mk("p_x", { status: "executed" });
    expect(primaryProposals({ ...inc, proposals: [done] }).map((p) => p.id)).toEqual(["p_x"]);
    expect(primaryProposals({ ...inc, proposals: [] })).toEqual([]);
  });
});
