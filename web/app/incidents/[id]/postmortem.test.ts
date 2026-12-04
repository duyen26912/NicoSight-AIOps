import { describe, expect, it, beforeEach } from "vitest";

import { ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";
import type { AuditRecord, User } from "@/lib/types";

import { mockGetIncidentAudit, mockGetPostMortem, mockPostMortemItems, mockSavePostMortem, setMockActor } from "./mock-backend";
import { activityRows, editableMemory, isIncidentEnded, memoryServiceError, overLimitKeys, SECTION_MAX, sectionsEqual } from "./postmortem";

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
