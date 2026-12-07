import { describe, expect, it } from "vitest";

import { NAV } from "@/components/app-nav";
import { APPROVALS_HREF, DATA_LIMIT, dataEntries, fold, matches, pageEntries } from "@/components/command-search";
import type { Incident } from "@/lib/types";

const incident = (id: string, services: string[], opened: string, summary?: string): Incident => ({
  id,
  status: "new",
  severity: "warning",
  services,
  root_cause: null,
  confidence: null,
  alert_ids: [],
  opened_at: opened,
  last_alert_at: opened,
  resolved_at: null,
  commander: null,
  commander_since: null,
  timeline: summary ? [{ at: opened, kind: "incident_opened", message: `Mở incident từ alertmanager: ${summary}` } as Incident["timeline"][number]] : [],
});

describe("pageEntries", () => {
  it("SRE không thấy Phê duyệt; chưa biết vai trò thì ẩn mục giới hạn vai trò", () => {
    for (const role of ["sre", null] as const) {
      const hrefs = pageEntries(role).map((p) => p.href);
      expect(hrefs).not.toContain(APPROVALS_HREF);
      expect(hrefs).toEqual(NAV.filter((n) => n.href !== APPROVALS_HREF).map((n) => n.href));
    }
  });

  it("Team Lead: covers every real page plus the approvals shortcut, without duplicates", () => {
    const pages = pageEntries("lead");
    expect(pages.map((p) => p.href)).toEqual(NAV.map((n) => n.href));
    expect(pages.map((p) => p.href)).toContain(APPROVALS_HREF);
    expect(pages.slice(0, 3).map((p) => p.href)).toEqual(["/dashboard", "/incidents", APPROVALS_HREF]);
    expect(new Set(pages.map((p) => p.id)).size).toBe(pages.length);
  });
});

describe("matches", () => {
  it("ignores case and Vietnamese diacritics", () => {
    expect(fold("Đề xuất Sự cố")).toBe("de xuat su co");
    expect(matches("duyet de", "Duyệt đề xuất")).toBe(true);
    expect(matches("AUDIT LOG", "Nhật ký audit", "audit log")).toBe(true);
    expect(matches("khong co", "Tổng quan")).toBe(false);
    expect(matches("  ", "bất kỳ")).toBe(true);
  });
});

describe("dataEntries", () => {
  const list = [
    incident("inc-old", ["checkout"], "2026-11-01T00:00:00Z", "ServiceLatencyHigh"),
    incident("inc-new", ["checkout", "cart"], "2026-12-01T00:00:00Z"),
  ];

  it("lists nothing before the user types", () => {
    expect(dataEntries(list, " ")).toEqual({ incidents: [], services: [] });
  });

  it("finds incidents newest first and services by name", () => {
    const found = dataEntries(list, "checkout");
    expect(found.incidents.map((e) => e.href)).toEqual(["/incidents/inc-new", "/incidents/inc-old"]);
    expect(found.services.map((e) => e.href)).toEqual(["/incidents?service=checkout"]);
    expect(dataEntries(list, "latency").incidents.map((e) => e.label)).toEqual(["ServiceLatencyHigh (inc-old)"]);
  });

  it("caps each kind", () => {
    const many = Array.from({ length: 9 }, (_, i) => incident(`inc-${i}`, [`svc-${i}`], "2026-12-01T00:00:00Z"));
    const found = dataEntries(many, "inc");
    expect(found.incidents).toHaveLength(DATA_LIMIT);
    expect(dataEntries(many, "svc").services).toHaveLength(DATA_LIMIT);
  });
});
