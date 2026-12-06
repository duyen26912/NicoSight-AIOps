import { describe, expect, it, beforeEach } from "vitest";

import { ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";
import type { AuditRecord, PostMortem, PostMortemReview, User } from "@/lib/types";

import {
  mockGetIncident,
  mockGetIncidentAudit,
  mockGetPostMortem,
  mockPostMortemItems,
  mockReviewPostMortem,
  mockSavePostMortem,
  setMockActor,
} from "./mock-backend";
import {
  activityRows,
  deriveReviewStatus,
  editableMemory,
  isIncidentEnded,
  lastReview,
  memoryServiceError,
  overLimitKeys,
  REVIEW_REASON_MAX,
  reviewButtons,
  reviewReasonError,
  reviewStatusOf,
  SECTION_MAX,
  sectionsEqual,
} from "./postmortem";

const sre: User = { username: "sre1", role: "sre", display_name: "SRE 1" };
const lead: User = { username: "lead1", role: "lead", display_name: "Lead 1" };
const ENDED = "inc-9a0b1c2d3e";

function code(fn: () => unknown): string | null {
  try {
    fn();
    return null;
  } catch (e) {
    return e instanceof ApiError ? `${e.status} ${e.code}` : String(e);
  }
}

describe("trạng thái incident và nội dung các phần", () => {
  it("chỉ incident đã kết thúc mới có post-mortem", () => {
    expect(["resolved", "failed", "rejected", "expired"].every((s) => isIncidentEnded(s as never))).toBe(true);
    expect(["new", "diagnosing", "uncertain", "awaiting_approval", "executing"].some((s) => isIncidentEnded(s as never))).toBe(false);
  });

  it("so sánh và kiểm tra giới hạn ký tự từng phần", () => {
    const a = { timeline: "a", root_cause: "b", remediation: "c", outcome: "d" };
    expect(sectionsEqual(a, { ...a })).toBe(true);
    expect(sectionsEqual(a, { ...a, outcome: "e" })).toBe(false);
    expect(overLimitKeys({ ...a, root_cause: "x".repeat(SECTION_MAX + 1) })).toEqual(["root_cause"]);
  });

  it("điền gợi ý từ bản nháp nhưng yêu cầu SRE chủ động chọn dùng", () => {
    expect(editableMemory(mocks.postmortem.draft)).toEqual({ ...mocks.postmortem.draft.memory, use: false });
    expect(editableMemory(mocks.postmortem.saved)).toEqual(mocks.postmortem.saved.memory);
    expect(editableMemory({ ...mocks.postmortem.saved, memory: null })).toMatchObject({ use: false, service: null });
  });

  it("kiểm tên Deployment nếu đã nhập và yêu cầu có service nếu chọn dùng", () => {
    const edit = editableMemory(mocks.postmortem.draft);
    expect(memoryServiceError({ ...edit, service: null })).toBeNull();
    expect(memoryServiceError({ ...edit, use: true, service: null })).not.toBeNull();
    expect(memoryServiceError({ ...edit, service: "apps/cart" })).not.toBeNull();
    expect(memoryServiceError({ ...edit, service: "x".repeat(64) })).not.toBeNull();
    expect(memoryServiceError({ ...edit, service: " cart-service " })).toBeNull();
  });
});

describe("mock post-mortem: xem, lưu, 409", () => {
  beforeEach(() => setMockActor(sre));

  it("incident chưa kết thúc: 409 INCIDENT_NOT_ENDED", () => {
    const open = mocks.incidents.find((i) => !isIncidentEnded(i.status))!;
    expect(code(() => mockGetPostMortem(open.id))).toBe("409 INCIDENT_NOT_ENDED");
  });

  it("SRE lưu thay đổi xác nhận và Memory hiển thị revision mới", () => {
    const first = mockGetPostMortem(ENDED);
    expect(first).toMatchObject({ status: "saved", revision: 1 });
    const memory = { ...editableMemory(first), use: false, service: "checkoutservice" };
    const saved = mockSavePostMortem(ENDED, { sections: first.sections, base_revision: first.revision, memory });
    expect(saved).toMatchObject({ status: "saved", revision: 2, saved_by: "sre1", memory });
    expect(mockPostMortemItems().find((pm) => pm.incident_id === ENDED)).toMatchObject({
      revision: 2, in_memory: false, service: "checkoutservice", cited_count: 1,
    });
  });

  it("base_revision cũ: 409 POSTMORTEM_CONFLICT, bản đã lưu không bị ghi đè", () => {
    const cur = mockGetPostMortem(ENDED);
    expect(code(() => mockSavePostMortem(ENDED, { sections: cur.sections, base_revision: cur.revision - 1 }))).toBe(
      "409 POSTMORTEM_CONFLICT",
    );
    expect(mockGetPostMortem(ENDED).revision).toBe(cur.revision);
  });

  it("gõ /409 mô phỏng người khác vừa lưu: revision tăng và lỗi 409", () => {
    const cur = mockGetPostMortem(ENDED);
    const err = code(() => mockSavePostMortem(ENDED, { sections: { ...cur.sections, timeline: "/409" }, base_revision: cur.revision }));
    expect(err).toBe("409 POSTMORTEM_CONFLICT");
    const latest = mockGetPostMortem(ENDED);
    expect(latest.revision).toBe(cur.revision + 1);
    expect(latest.saved_by).toBe("sre2");
    expect(latest.memory).toEqual(cur.memory);
  });

  it("Team Lead đọc được nhưng không lưu được (403)", () => {
    setMockActor(lead);
    const cur = mockGetPostMortem(ENDED);
    expect(code(() => mockSavePostMortem(ENDED, { sections: cur.sections, base_revision: cur.revision }))).toBe("403 ROLE_FORBIDDEN");
  });
});

describe("dòng Hoạt động", () => {
  const rec = (id: number, at: string, over: Partial<AuditRecord>): AuditRecord => ({
    id,
    at,
    actor: "sre2",
    action: "proposal.submit",
    target: "p_1",
    outcome: "ok",
    detail: {},
    prev_hash: "",
    hash: "",
    ...over,
  });

  it("mới nhất trước, dùng nhãn trang Nhật ký audit, giữ lý do và lần bị chặn", () => {
    const rows = activityRows({
      chain_ok: true,
      broken_at: null,
      items: [
        rec(1, "2026-11-20T01:05:00Z", {}),
        rec(2, "2026-11-20T01:05:30Z", { action: "proposal.approve", outcome: "blocked", detail: { code: "ROLE_FORBIDDEN", message: "Cần vai trò lead" } }),
        rec(3, "2026-11-20T01:06:00Z", { actor: "lead1", action: "proposal.reject", detail: { reason: "chưa đủ bằng chứng", role: "lead" } }),
        rec(4, "2026-11-20T01:00:00Z", { actor: "sre1", action: "incident.view", target: ENDED }),
      ],
    });
    expect(rows.map((r) => r.id)).toEqual([3, 2, 1, 4]);
    expect(rows[0]).toMatchObject({ label: "Từ chối", note: "chưa đủ bằng chứng", role: "Team Lead" });
    expect(rows[1]).toMatchObject({ label: "Duyệt", outcome: "blocked", note: "ROLE_FORBIDDEN: Cần vai trò lead" });
    expect(rows[3].label).toBe("Xem incident");
  });

  it("mock audit của incident đã xử lý có đủ các bước, incident khác rỗng", () => {
    setMockActor(sre);
    expect(activityRows(mockGetIncidentAudit(ENDED)).length).toBeGreaterThan(0);
    expect(activityRows(mockGetIncidentAudit("inc-000000"))).toEqual([]);
  });

  it("chưa có log thì danh sách rỗng", () => {
    expect(activityRows(null)).toEqual([]);
  });
});

// ---------------- G6-10: review sau sự cố ----------------
const rv = (seq: number, action: PostMortemReview["action"], revision: number): PostMortemReview => ({
  seq, action, revision, reason: action === "close" ? null : "lý do", actor: "lead1", at: `2026-11-20T0${seq}:00:00Z`,
});

describe("deriveReviewStatus (cùng luật backend derive_review_status)", () => {
  it("chưa kết thúc thắng mọi thứ; chưa lưu là pending", () => {
    expect(deriveReviewStatus("awaiting_approval", 3, [rv(1, "close", 3)])).toBe("not_ended");
    expect(["resolved", "failed", "rejected", "expired"].map((s) => deriveReviewStatus(s as never, 0, []))).toEqual(Array(4).fill("pending"));
  });

  it.each([
    [1, [], "in_review"],
    [2, [rv(1, "close", 1), rv(2, "reopen", 1)], "in_review"],
    [1, [rv(1, "return", 1)], "changes_requested"],
    [2, [rv(1, "return", 1)], "in_review"],
    [2, [rv(1, "close", 2)], "closed"],
  ] as const)("revision %i, reviews %j → %s", (latest, reviews, expected) => {
    expect(deriveReviewStatus("resolved", latest, reviews)).toBe(expected);
  });
});

describe("nút review và lý do", () => {
  const pm = (review_status: PostMortem["review_status"], reviews: PostMortemReview[] = []) => ({ ...mocks.postmortem.saved, review_status, reviews });

  it("chỉ Team Lead thấy nút; đóng / trả lại khi chờ review, mở lại khi đã đóng", () => {
    expect(reviewButtons(pm("in_review"), "resolved", "lead")).toEqual({ close: true, closeBlocked: null, return: true, reopen: false });
    expect(reviewButtons(pm("closed"), "resolved", "lead")).toEqual({ close: false, closeBlocked: null, return: false, reopen: true });
    for (const status of ["pending", "changes_requested", "not_ended"] as const) {
      expect(reviewButtons(pm(status), "resolved", "lead")).toEqual({ close: false, closeBlocked: null, return: false, reopen: false });
    }
    for (const status of ["in_review", "closed"] as const) {
      expect(Object.values(reviewButtons(pm(status), "resolved", "sre")).some(Boolean)).toBe(false);
    }
  });

  it("incident không resolved (failed / expired…): trả lại được, Đóng bị khoá kèm lý do", () => {
    const b = reviewButtons(pm("in_review"), "failed", "lead");
    expect(b.return).toBe(true);
    expect(b.closeBlocked).toContain("resolved");
  });

  it("lần review cuối, theo loại thao tác", () => {
    const p = pm("in_review", [rv(1, "return", 1), rv(2, "close", 2), rv(3, "reopen", 2)]);
    expect(lastReview(p)?.action).toBe("reopen");
    expect(lastReview(p, "return")?.seq).toBe(1);
    expect(lastReview(pm("pending"))).toBeNull();
  });

  it("lý do bắt buộc, tối đa 2000 ký tự sau khi bỏ khoảng trắng", () => {
    expect(reviewReasonError("   ")).not.toBeNull();
    expect(reviewReasonError(" ".repeat(10) + "x".repeat(REVIEW_REASON_MAX) + " ")).toBeNull();
    expect(reviewReasonError("x".repeat(REVIEW_REASON_MAX + 1))).not.toBeNull();
  });

  it("review_status của incident: chưa kết thúc → not_ended; thiếu trường thì null (không đoán)", () => {
    expect(reviewStatusOf({ status: "diagnosing", review_status: null })).toBe("not_ended");
    expect(reviewStatusOf({ status: "resolved", review_status: "closed" })).toBe("closed");
    expect(reviewStatusOf({ status: "resolved" })).toBeNull();
    expect(reviewStatusOf({ status: "resolved", review_status: "not_ended" })).toBeNull();
  });
});

describe("mock review: đóng / trả lại / mở lại", () => {
  const EXPIRED = "inc-0a1b2c3d4e"; // fixture: bị trả lại (changes_requested)
  const review = (id: string, action: PostMortemReview["action"], revision: number, reason: string | null = null) =>
    mockReviewPostMortem(id, { action, revision, reason });
  const kinds = (id: string) => mockGetIncident(id).timeline.map((e) => e.kind).filter((k) => k === "postmortem_saved" || k.startsWith("review_"));

  it("vòng đủ: trả lại → SRE sửa → đóng (khoá sửa) → mở lại; danh sách / chi tiết đổi theo", () => {
    setMockActor(sre);
    const start = mockGetPostMortem(ENDED);
    expect(start.review_status).toBe("in_review");
    expect(mockGetIncident(ENDED).review_status).toBe("in_review");

    setMockActor(lead);
    const returned = review(ENDED, "return", start.revision, "  Thiếu mốc rollback  ");
    expect(returned).toMatchObject({ review_status: "changes_requested" });
    expect(returned.reviews.at(-1)).toMatchObject({ action: "return", reason: "Thiếu mốc rollback", actor: "lead1", revision: start.revision });
    expect(mockGetIncident(ENDED).review_status).toBe("changes_requested");

    setMockActor(sre);
    const fixed = mockSavePostMortem(ENDED, { sections: start.sections, base_revision: start.revision, memory: start.memory });
    expect(fixed.review_status).toBe("in_review");

    setMockActor(lead);
    const closed = review(ENDED, "close", fixed.revision);
    expect(closed.review_status).toBe("closed");
    expect(lastReview(closed, "close")).toMatchObject({ actor: "lead1", reason: null });

    setMockActor(sre);
    expect(code(() => mockSavePostMortem(ENDED, { sections: fixed.sections, base_revision: fixed.revision }))).toBe("409 POSTMORTEM_CLOSED");

    setMockActor(lead);
    expect(review(ENDED, "reopen", fixed.revision, "Bổ sung số liệu").review_status).toBe("in_review");
    expect(kinds(ENDED).slice(-4)).toEqual(["review_returned", "postmortem_saved", "review_closed", "review_reopened"]);
  });

  it("lỗi theo đúng luật backend", () => {
    setMockActor(sre);
    const cur = mockGetPostMortem(ENDED);
    expect(code(() => review(ENDED, "close", cur.revision))).toBe("403 ROLE_FORBIDDEN");
    setMockActor(lead);
    expect(code(() => review(ENDED, "return", cur.revision, "   "))).toBe("422 VALIDATION_ERROR");
    expect(code(() => review(ENDED, "reopen", cur.revision, "x".repeat(REVIEW_REASON_MAX + 1)))).toBe("422 VALIDATION_ERROR");
    expect(code(() => review("inc-khong-co", "close", 1))).toBe("404 NOT_FOUND");
    expect(code(() => review(EXPIRED, "close", 2))).toBe("409 INCIDENT_NOT_RESOLVED");
    expect(code(() => review(EXPIRED, "return", 2, "lần 2"))).toBe("409 INVALID_REVIEW_TRANSITION");
    expect(code(() => review(ENDED, "reopen", cur.revision, "x"))).toBe("409 INVALID_REVIEW_TRANSITION"); // đang chờ review
    expect(code(() => review(ENDED, "close", cur.revision - 1))).toBe("409 REVIEW_CONFLICT");
    expect(mockGetPostMortem(ENDED).review_status).toBe("in_review"); // không đổi gì
  });

  it("gõ /409 trong lý do mô phỏng SRE vừa lưu: 409 REVIEW_CONFLICT, revision tăng", () => {
    setMockActor(lead);
    const cur = mockGetPostMortem(ENDED);
    expect(code(() => review(ENDED, "return", cur.revision, "/409"))).toBe("409 REVIEW_CONFLICT");
    const latest = mockGetPostMortem(ENDED);
    expect(latest).toMatchObject({ revision: cur.revision + 1, saved_by: "sre2", review_status: "in_review" });
  });
});
