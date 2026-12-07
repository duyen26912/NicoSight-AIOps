// Thẻ thống kê màn danh sách: G6-10 thêm "Chờ post-mortem" (pending + changes_requested) và "Chờ review" (in_review);
// các số cũ (đang mở, chờ duyệt, đã xử lý hôm nay…) không đổi.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentListItem, ReviewStatus } from "@/lib/types";

import { computeKpis } from "./kpi";

const base = mocks.incidents[0] as IncidentListItem;
const inc = (id: string, review_status: ReviewStatus | null, over: Partial<IncidentListItem> = {}): IncidentListItem => ({
  ...base, id, status: "resolved", review_status, resolved_at: null, ...over,
});

describe("computeKpis", () => {
  it("đếm post-mortem còn nợ và chờ review theo review_status", () => {
    const k = computeKpis([
      inc("a", "pending"),
      inc("b", "changes_requested"),
      inc("c", "changes_requested"),
      inc("d", "in_review"),
      inc("e", "closed"),
      inc("f", "not_ended", { status: "diagnosing" }),
      inc("g", null),
    ]);
    expect(k).toMatchObject({ postmortemDue: 3, changesRequested: 2, inReview: 1 });
  });

  it("số cũ giữ nguyên định nghĩa (đã xử lý hôm nay chỉ tính resolved_at hôm nay)", () => {
    const now = new Date("2026-11-20T12:00:00");
    const k = computeKpis(
      [inc("a", "closed", { resolved_at: new Date("2026-11-20T09:00:00").toISOString() }), inc("b", "in_review", { resolved_at: "2026-11-01T09:00:00Z" })],
      now,
    );
    expect(k.resolvedToday).toBe(1);
    expect(k.open).toBe(0);
  });

  it("mock danh sách: 1 chờ review, 1 bị trả lại, 7 không cần post-mortem", () => {
    // postmortemDue 4: inc-016e3985a6 (HITL), inc-3c4d5e6f70 (failed), inc-a1c0de0006 (SEV0 kéo dài 25 phút) chưa có
    // post-mortem + 1 bị trả lại. 7 incident tự hết vài phút, không HITL (v2.39) không cần post-mortem.
    expect(computeKpis(mocks.incidents)).toMatchObject({ inReview: 1, postmortemDue: 4, changesRequested: 1, notRequired: 7 });
  });
});
