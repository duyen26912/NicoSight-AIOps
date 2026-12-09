// Menu sidebar (G5-40): nhóm, mục Phê duyệt và cách sáng mục đang mở.
import { describe, expect, it } from "vitest";

import { APPROVALS_HREF, isNavActive, NAV, NAV_GROUPS, pathAfterSwitch, visibleFor } from "./app-nav";

const q = (s: string) => new URLSearchParams(s);

describe("NAV_GROUPS", () => {
  it("Tổng quan đứng riêng, ba nhóm Vận hành / Quản trị / Thử nghiệm, đúng thứ tự mục", () => {
    expect(NAV_GROUPS.map((g) => g.label)).toEqual([null, "Vận hành", "Quản trị", "Thử nghiệm"]);
    expect(NAV_GROUPS.map((g) => g.items.map((i) => i.href))).toEqual([
      ["/dashboard"],
      ["/incidents", APPROVALS_HREF, "/agent", "/memory"],
      ["/audit", "/finops"],
      ["/chaos", "/eval"],
    ]);
    expect(new Set(NAV.map((n) => n.href)).size).toBe(NAV.length);
  });
});

describe("isNavActive", () => {
  it("trang Phê duyệt có đường dẫn riêng: chỉ mục Phê duyệt sáng", () => {
    expect(isNavActive(APPROVALS_HREF, "/approvals", q("tab=rejected"))).toBe(true);
    expect(isNavActive("/incidents", "/approvals", q(""))).toBe(false);
    expect(isNavActive(APPROVALS_HREF, "/incidents", q("status=awaiting_approval"))).toBe(false);
    expect(isNavActive("/incidents", "/incidents", q("status=awaiting_approval"))).toBe(true);
  });

  it("trang chi tiết incident thuộc Incident; chưa đọc được query thì theo đường dẫn", () => {
    expect(isNavActive("/incidents", "/incidents/inc-1", q(""))).toBe(true);
    expect(isNavActive("/incidents", "/incidents", null)).toBe(true);
    expect(isNavActive(APPROVALS_HREF, "/incidents", null)).toBe(false);
    expect(isNavActive("/audit", "/auditx", q(""))).toBe(false);
  });
});

describe("visibleFor", () => {
  const approvals = NAV.find((n) => n.href === APPROVALS_HREF)!;
  it("Phê duyệt chỉ Team Lead thấy; mục khác mọi vai trò", () => {
    expect(visibleFor(approvals, "lead")).toBe(true);
    expect(visibleFor(approvals, "sre")).toBe(false);
    expect(visibleFor(approvals, null)).toBe(false);
    expect(NAV.filter((n) => n.href !== APPROVALS_HREF).every((n) => visibleFor(n, "sre"))).toBe(true);
  });
});

describe("pathAfterSwitch (G6-28)", () => {
  it("giữ trang đang mở kèm query", () => {
    expect(pathAfterSwitch("/incidents/inc-1", "?tab=rca", "lead")).toBe("/incidents/inc-1?tab=rca");
    expect(pathAfterSwitch("/audit", "", "sre")).toBe("/audit");
  });

  it("trang chỉ dành cho Team Lead: SRE về Tổng quan, Team Lead ở lại", () => {
    expect(pathAfterSwitch(APPROVALS_HREF, "?tab=rejected", "sre")).toBe("/dashboard");
    expect(pathAfterSwitch(APPROVALS_HREF, "?tab=rejected", "lead")).toBe("/approvals?tab=rejected");
  });
});
