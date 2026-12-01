// Chu kỳ poll theo tầng của màn chi tiết (spec §8): 3 s khi incident có việc đang chạy, 15 s khi yên.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentDetail } from "@/lib/types";

import { isBusyIncident } from "./hooks";

const awaiting = mocks.incidentById["inc-7f3a9c21d0"];
const resolved = mocks.incidentById["inc-9a0b1c2d3e"];

describe("isBusyIncident", () => {
  it("is busy before the first load (poll fast until we know)", () => {
    expect(isBusyIncident(null)).toBe(true);
  });

  it("is busy while a proposal awaits a decision", () => {
    expect(isBusyIncident(awaiting)).toBe(true);
  });

  it("is idle once resolved with nothing pending or executing", () => {
    expect(isBusyIncident(resolved)).toBe(false);
  });

  it("follows proposals, not only incident.status (status mirrors the last proposal event)", () => {
    const p = awaiting.proposals[0];
    const rejectedButPending: IncidentDetail = { ...awaiting, status: "rejected", proposals: [{ ...p, status: "pending" }] };
    expect(isBusyIncident(rejectedButPending)).toBe(true);
    const executing: IncidentDetail = { ...resolved, proposals: [{ ...p, status: "executing" }] };
    expect(isBusyIncident(executing)).toBe(true);
  });
});
