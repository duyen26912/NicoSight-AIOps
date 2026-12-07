// v2.41: UI chỉ hiện thao tác đúng vai trò; vai trò khác thấy dòng trạng thái thay vì nút để bấm rồi bị chặn.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Proposal, User } from "@/lib/types";

import { canCreateProposal, isStaleDraft, proposalRoleView } from "./role-actions";

const base = mocks.incidentById["inc-7f3a9c21d0"].proposals[0] as Proposal;
const NOW = Date.parse("2026-11-20T02:00:00Z");
const pending: Proposal = {
  ...base,
  status: "pending",
  requester: "sre1",
  submitted_at: "2026-11-20T01:55:00Z",
  expires_at: "2026-11-20T02:10:00Z",
};
const draft: Proposal = { ...base, status: "draft", requester: null, submitted_at: null, expires_at: null };
const sre1: User = { username: "sre1", role: "sre", display_name: "SRE 1" };
const sre2: User = { username: "sre2", role: "sre", display_name: "SRE 2" };
const lead: User = { username: "lead1", role: "lead", display_name: "Lead 1" };
const open = { status: "awaiting_approval" as const, commander: "sre1" };

describe("proposalRoleView: đề xuất chờ duyệt", () => {
  it("Team Lead có Duyệt / Từ chối, không có dòng chờ", () => {
    expect(proposalRoleView(pending, open, lead, NOW)).toEqual({ buttons: "decide", note: null });
  });

  it("SRE gửi duyệt: không có nút, thấy ô xanh 'Đã gửi duyệt' kèm hạn", () => {
    const v = proposalRoleView(pending, open, sre1, NOW);
    expect(v.buttons).toBeNull();
    expect(v.note).toMatchObject({ tone: "success", title: "Đã gửi duyệt · chờ Team Lead" });
    expect(v.note?.detail).toContain("Bạn đã gửi duyệt");
    expect(v.note?.detail).toContain("còn 10:00");
  });

  it("SRE khác: không có nút, thấy ai đã gửi", () => {
    const v = proposalRoleView(pending, open, sre2, NOW);
    expect(v.buttons).toBeNull();
    expect(v.note).toMatchObject({ tone: "info", title: "Đang chờ Team Lead duyệt" });
    expect(v.note?.detail).toContain("sre1 đã gửi duyệt");
  });

  it("quá hạn nhưng backend chưa kịp chuyển Hết hạn: SRE được báo sắp gửi lại được", () => {
    const v = proposalRoleView(pending, open, sre1, Date.parse("2026-11-20T02:11:00Z"));
    expect(v.note?.detail).toContain("sắp chuyển sang Hết hạn");
  });

  it("incident tự hết trong lúc chờ: SRE được báo Team Lead sẽ quyết định (không gợi ý SRE từ chối)", () => {
    const v = proposalRoleView(pending, { status: "resolved", commander: "sre1" }, sre1, NOW);
    expect(v.note?.detail).toContain("Team Lead sẽ quyết định");
  });
});

describe("proposalRoleView: nháp / hết hạn", () => {
  it("SRE là IC hoặc chưa có IC → nút Gửi duyệt", () => {
    expect(proposalRoleView(draft, open, sre1, NOW)).toEqual({ buttons: "submit", note: null });
    expect(proposalRoleView(draft, { ...open, commander: null }, sre2, NOW)).toEqual({ buttons: "submit", note: null });
  });

  it("SRE không phải IC → không có nút, thấy chờ IC gửi", () => {
    const v = proposalRoleView(draft, open, sre2, NOW);
    expect(v.buttons).toBeNull();
    expect(v.note?.title).toBe("Chờ sre1 (Incident Commander) gửi duyệt");
  });

  it("Team Lead → không có Gửi duyệt, thấy chờ SRE / IC gửi (lại)", () => {
    expect(proposalRoleView(draft, { ...open, commander: null }, lead, NOW)).toMatchObject({
      buttons: null,
      note: { tone: "info", title: "Chờ SRE gửi duyệt" },
    });
    expect(proposalRoleView({ ...draft, status: "expired" }, open, lead, NOW).note?.title).toBe(
      "Hết hạn · chờ sre1 (Incident Commander) gửi duyệt lại",
    );
  });

  it("incident đã xử lý xong → bản nháp không còn hiệu lực: không nút, không dòng chờ", () => {
    const done = { status: "resolved" as const, commander: "sre1" };
    expect(isStaleDraft(draft, done)).toBe(true);
    for (const u of [sre1, lead]) expect(proposalRoleView(draft, done, u, NOW)).toEqual({ buttons: null, note: null });
  });
});

describe("proposalRoleView: còn lại", () => {
  it("chưa biết người đăng nhập → không nút", () => {
    expect(proposalRoleView(pending, open, null, NOW)).toEqual({ buttons: null, note: null });
  });

  it("đã quyết định / đang chạy → không nút cho ai", () => {
    for (const status of ["executing", "executed", "rejected", "rolled_back", "escalated"] as const) {
      for (const u of [sre1, lead]) expect(proposalRoleView({ ...pending, status }, open, u, NOW).buttons).toBeNull();
    }
  });

  it("chỉ SRE tự tạo đề xuất", () => {
    expect(canCreateProposal(sre1)).toBe(true);
    expect(canCreateProposal(lead)).toBe(false);
    expect(canCreateProposal(null)).toBe(false);
  });
});
