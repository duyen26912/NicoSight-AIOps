// Biểu đồ xu hướng phủ đúng khoảng mà các thẻ dùng: incident đầu kỳ (ngày / giờ chỉ nằm trong kỳ một phần) vẫn hiện.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Incident } from "@/lib/types";

import { computeDashboard } from "./data";

const H = 3_600_000;
const base = mocks.incidents[0] as Incident;
const inc = (id: string, opened: number, resolved: number | null = null): Incident => ({
  ...base,
  id,
  opened_at: new Date(opened).toISOString(),
  last_alert_at: new Date(opened).toISOString(),
  resolved_at: resolved === null ? null : new Date(resolved).toISOString(),
  timeline: [],
});

describe("computeDashboard chart range", () => {
  // "Bây giờ" 00:05 giờ máy; incident mở 7 ngày trước + 8 giờ → trong kỳ 7 ngày nhưng ở ngày đầu (chỉ một phần).
  const now = new Date(2026, 10, 27, 0, 5).getTime();
  const early = now - 7 * 24 * H + 8 * H;

  it("7 days: the incident counted in the cards also appears on the chart", () => {
    const s = computeDashboard([inc("a", early, early + H)], "7d", now);
    expect(s.newCount).toBe(1);
    expect(s.chart.reduce((n, c) => n + c.opened, 0)).toBe(1);
    expect(s.chart.reduce((n, c) => n + c.resolved, 0)).toBe(1);
    expect(s.chart.length).toBe(8);
  });

  it("24 hours: an incident in the first partial hour is on the chart", () => {
    const t = now - 24 * H + 10 * 60_000;
    const s = computeDashboard([inc("b", t)], "24h", now);
    expect(s.newCount).toBe(1);
    expect(s.chart.reduce((n, c) => n + c.opened, 0)).toBe(1);
  });
});
