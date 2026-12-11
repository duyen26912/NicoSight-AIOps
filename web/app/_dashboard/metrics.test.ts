// Chỉ số bổ sung của Tổng quan: MTTR / MTTD-AI, chất lượng AI, hạn duyệt, đề xuất gửi duyệt được.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Incident, IncidentDetail, IncidentListItem, Proposal } from "@/lib/types";

import { computeAiQuality, computeTiming, formatDuration, pendingDeadline, reviewQueue, submittableProposals } from "./metrics";

const H = 3_600_000;
const REF = Date.parse("2026-11-20T12:00:00Z");
const iso = (t: number) => new Date(t).toISOString();
const base = mocks.incidents[0] as Incident;
const inc = (id: string, over: Partial<Incident>): Incident => ({ ...base, id, timeline: [], resolved_at: null, confidence: null, ...over });

describe("computeTiming", () => {
  it("MTTR = mean(resolved_at − opened_at) in range, MTTD-AI = mean(first rca_completed − opened_at)", () => {
    const list = [
      inc("a", { opened_at: iso(REF - 5 * H), resolved_at: iso(REF - 4 * H), timeline: [{ at: iso(REF - 5 * H + 120_000), kind: "rca_completed", message: "", alert_id: null }] }),
      inc("b", { opened_at: iso(REF - 3 * H), resolved_at: iso(REF - H), timeline: [{ at: iso(REF - 3 * H + 240_000), kind: "rca_completed", message: "", alert_id: null }] }),
    ];
    const t = computeTiming(list, REF, 24 * H);
    expect(t.mttrMs).toBe(1.5 * H);
    expect(t.mttdMs).toBe(180_000);
    expect([t.resolvedN, t.diagnosedN]).toEqual([2, 2]);
  });

  it("no data → null (never 0); previous period is compared separately", () => {
    const t = computeTiming([inc("x", { opened_at: iso(REF - 2 * H) })], REF, 24 * H);
    expect(t.mttrMs).toBeNull();
    expect(t.mttdMs).toBeNull();
    const prev = computeTiming([inc("p", { opened_at: iso(REF - 30 * H), resolved_at: iso(REF - 28 * H) })], REF, 24 * H);
    expect(prev.prevMttrMs).toBe(2 * H);
    expect(computeTiming([], REF, Infinity).prevMttrMs).toBeNull();
  });
});

describe("computeAiQuality", () => {
  it("confidence mix + uncertain rate for incidents opened in range", () => {
    const q = computeAiQuality(
      [
        inc("h", { opened_at: iso(REF - H), confidence: "high" }),
        inc("m", { opened_at: iso(REF - H), confidence: "medium" }),
        inc("u", { opened_at: iso(REF - H), confidence: "uncertain" }),
        inc("u2", { opened_at: iso(REF - H), confidence: "uncertain" }),
        inc("n", { opened_at: iso(REF - H), confidence: null }),
        inc("old", { opened_at: iso(REF - 48 * H), confidence: "high" }),
      ],
      REF,
      24 * H,
    );
    expect(q.mix).toEqual({ high: 1, medium: 1, uncertain: 2 });
    expect(q.uncertainRate).toBe(0.5);
    // G7-04: thẻ ghi "4 / 5 incident … đã có kết luận" (incident chưa có kết luận vẫn tính vào mẫu số).
    expect([q.diagnosed, q.opened]).toEqual([4, 5]);
    expect(computeAiQuality([], REF, 24 * H).uncertainRate).toBeNull();
  });
});

describe("pendingDeadline / submittableProposals", () => {
  const d = mocks.incidentById["inc-7f3a9c21d0"] as IncidentDetail;
  const p = d.proposals[0] as Proposal;
  it("earliest expires_at among pending proposals, with the count", () => {
    const detail: IncidentDetail = {
      ...d,
      proposals: [
        { ...p, id: "a", status: "pending", expires_at: "2026-11-20T02:10:00Z" },
        { ...p, id: "b", status: "pending", expires_at: "2026-11-20T02:05:00Z" },
        { ...p, id: "c", status: "draft", expires_at: null },
      ],
    };
    expect(pendingDeadline(detail)).toEqual({ expiresAt: Date.parse("2026-11-20T02:05:00Z"), count: 2 });
    expect(pendingDeadline(undefined)).toEqual({ expiresAt: null, count: 0 });
  });
  it("drafts / expired are submittable, but not on a resolved incident", () => {
    const detail: IncidentDetail = { ...d, status: "awaiting_approval", proposals: [{ ...p, status: "draft" }, { ...p, id: "e", status: "expired" }, { ...p, id: "x", status: "executed" }] };
    expect(submittableProposals(detail).map((x) => x.status)).toEqual(["draft", "expired"]);
    expect(submittableProposals({ ...detail, status: "resolved" })).toEqual([]);
  });
});

describe("reviewQueue (G6-10)", () => {
  const item = (id: string, over: Partial<IncidentListItem>): IncidentListItem => ({ ...inc(id, { status: "resolved" }), review_status: "in_review", ...over });
  const ev = (kind: string, at: number) => ({ at: iso(at), kind, message: "", alert_id: null });

  it("only in_review, waiting longest first; waiting since = last save / reopen, else resolved_at", () => {
    const q = reviewQueue([
      item("new", { timeline: [ev("postmortem_saved", REF - H)] }),
      item("old", { timeline: [ev("postmortem_saved", REF - 9 * H), ev("postmortem_saved", REF - 5 * H)] }),
      item("reopened", { timeline: [ev("postmortem_saved", REF - 9 * H), ev("review_closed", REF - 8 * H), ev("review_reopened", REF - 2 * H)] }),
      item("no-event", { resolved_at: iso(REF - 3 * H) }),
      item("nothing", {}),
      item("closed", { review_status: "closed" }),
      item("returned", { review_status: "changes_requested" }),
    ]);
    expect(q.items.map((x) => x.inc.id)).toEqual(["old", "no-event", "reopened", "new", "nothing"]);
    expect(q.items[0].since).toBe(REF - 5 * H);
    expect(q.items.at(-1)!.since).toBeNull();
    expect(q.count).toBe(5);
  });

  it("empty when nothing waits", () => {
    expect(reviewQueue([])).toEqual({ items: [], count: 0 });
  });
});

describe("formatDuration", () => {
  it("human units, '—' for missing", () => {
    expect(formatDuration(45_000)).toBe("45 giây");
    expect(formatDuration(3 * 60_000)).toBe("3 phút");
    expect(formatDuration(84 * 60_000)).toBe("1 giờ 24 phút");
    expect(formatDuration(26 * H)).toBe("1 ngày 2 giờ");
    expect(formatDuration(null)).toBe("—");
  });
});
