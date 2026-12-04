// Menu sidebar (G5-36): nhóm, mục Duyệt đề xuất và cách sáng mục đang mở.
import { describe, expect, it } from "vitest";

import { APPROVALS_HREF, isNavActive, NAV, NAV_GROUPS } from "./app-nav";

const q = (s: string) => new URLSearchParams(s);

describe("NAV_GROUPS", () => {
  it("Tổng quan đứng riêng, rồi Vận hành / Quản trị / Thử nghiệm", () => {
    expect(NAV_GROUPS.map((g) => g.label)).toEqual([null, "Vận hành", "Quản trị", "Thử nghiệm"]);
    expect(NAV_GROUPS[1].items.map((i) => i.href)).toEqual(["/incidents", APPROVALS_HREF, "/agent", "/memory"]);
    expect(NAV_GROUPS[2].items.map((i) => i.href)).toEqual(["/audit", "/finops"]);
    expect(new Set(NAV.map((n) => n.href)).size).toBe(NAV.length);
  });
});

describe("isNavActive", () => {
  it("danh sách incident thường: Incident sáng, Duyệt đề xuất không", () => {
    expect(isNavActive("/incidents", "/incidents", q(""))).toBe(true);
    expect(isNavActive(APPROVALS_HREF, "/incidents", q(""))).toBe(false);
    expect(isNavActive("/incidents", "/incidents", q("status=resolved"))).toBe(true);
  });

  it("lọc Chờ duyệt: Duyệt đề xuất sáng thay Incident", () => {
    expect(isNavActive(APPROVALS_HREF, "/incidents", q("status=awaiting_approval&page=2"))).toBe(true);
    expect(isNavActive("/incidents", "/incidents", q("status=awaiting_approval"))).toBe(false);
  });

  it("trang chi tiết incident thuộc Incident; chưa đọc được query thì theo đường dẫn", () => {
    expect(isNavActive("/incidents", "/incidents/inc-1", q(""))).toBe(true);
    expect(isNavActive("/incidents", "/incidents", null)).toBe(true);
    expect(isNavActive(APPROVALS_HREF, "/incidents", null)).toBe(false);
    expect(isNavActive("/audit", "/auditx", q(""))).toBe(false);
  });
});
