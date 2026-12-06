// Tab Timeline: chỉ sự kiện backend có; người thực hiện lấy từ dữ liệu có cấu trúc, không đoán.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentDetail, Proposal } from "@/lib/types";

import { buildTimeline } from "./timeline";

const awaiting = mocks.incidentById["inc-7f3a9c21d0"];
const resolved = mocks.incidentById["inc-9a0b1c2d3e"];

describe("buildTimeline", () => {
  it("never adds or drops events: one row per backend timeline event", () => {
    expect(buildTimeline(awaiting)).toHaveLength(awaiting.timeline.length);
    // resolved fixture has an executed proposal but no proposal events in its timeline → none are invented
    expect(buildTimeline(resolved).map((r) => r.kind)).toEqual(["incident_opened", "commander_assigned", "incident_resolved"]);
  });

  it("orders oldest → newest and maps kinds to event names", () => {
    const rows = buildTimeline(awaiting);
    expect(rows.map((r) => r.label)).toEqual([
      "Phát hiện incident",
      "Gom alert",
      "Gom alert",
      "Gom alert",
      "Chẩn đoán xong",
      "Nhận Incident Commander",
      "Gửi duyệt",
    ]);
    const times = rows.map((r) => Date.parse(r.at));
    expect([...times].sort((a, b) => a - b)).toEqual(times);
  });

  it("actors come from structured data only", () => {
    const rows = buildTimeline(awaiting);
    expect(rows[0].actor).toBe("alertmanager"); // incident_opened → first alert's source
    expect(rows[1].actor).toBe("alertmanager"); // alert_firing → alert.source via alert_id
    expect(rows[4].actor).toBe("AI Agent"); // rca_completed
    expect(rows[5].actor).toBe("sre1"); // commander_assigned → commander (commander_since matches, G5-21)
    expect(rows[6].actor).toBe("sre1"); // proposal_submitted → requester (submitted_at matches)
    expect(buildTimeline(resolved)[2].actor).toBe("Hệ thống"); // incident_resolved
  });

  it("leaves the actor empty when no proposal timestamp is close enough (no guessing)", () => {
    const p = awaiting.proposals[0] as Proposal;
    const inc: IncidentDetail = {
      ...awaiting,
      proposals: [{ ...p, submitted_at: "2026-11-20T05:00:00Z" }], // e.g. overwritten by a later resubmit
    };
    expect(buildTimeline(inc).find((r) => r.kind === "proposal_submitted")?.actor).toBeNull();
  });

  it("categories for colour coding: alert / diagnosis / approval / system", () => {
    expect(buildTimeline(awaiting).map((r) => r.category)).toEqual(["system", "alert", "alert", "alert", "diagnosis", "approval", "approval"]);
    expect(buildTimeline(awaiting)[1].alertId).toBe("al_1");
  });

  it("G6-9 post-mortem / review events: named, review grouped under approval, no actor parsed from the message", () => {
    const inc: IncidentDetail = {
      ...resolved,
      timeline: [
        { at: "2026-11-20T02:00:00Z", kind: "postmortem_saved", message: "sre1 lưu post-mortem revision 1", alert_id: null },
        { at: "2026-11-20T02:10:00Z", kind: "review_returned", message: "lead1 trả lại review post-mortem (revision 1): thiếu số liệu", alert_id: null },
        { at: "2026-11-20T02:20:00Z", kind: "review_closed", message: "lead1 đóng review post-mortem (revision 2)", alert_id: null },
        { at: "2026-11-20T02:30:00Z", kind: "review_reopened", message: "lead1 mở lại review post-mortem (revision 2): bổ sung", alert_id: null },
      ],
    };
    const rows = buildTimeline(inc);
    expect(rows.map((r) => r.label)).toEqual(["Lưu post-mortem", "Trả lại post-mortem", "Đóng review post-mortem", "Mở lại review post-mortem"]);
    expect(rows.map((r) => r.category)).toEqual(["system", "approval", "approval", "approval"]);
    expect(rows.every((r) => r.actor === null)).toBe(true);
  });

  it("unknown kinds keep the raw kind as the name", () => {
    const inc: IncidentDetail = { ...awaiting, timeline: [{ at: "2026-11-20T02:00:00Z", kind: "custom_kind", message: "", alert_id: null }] };
    expect(buildTimeline(inc)[0]).toMatchObject({ label: "custom_kind", actor: null, description: null });
  });
});
