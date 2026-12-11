import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Incident } from "@/lib/types";

import { axisTicks, computeKpis, computeTotalTrend, formatShortDuration, percentChange, wasOpenAt } from "./kpi";

const H = 3_600_000;
const D = 24 * H;
const REF = Date.parse("2026-11-30T12:00:00Z");
const iso = (t: number) => new Date(t).toISOString();
const base = mocks.incidents[0] as Incident;
const inc = (over: Partial<Incident>): Incident => ({
  ...base,
  status: "new",
  severity: "warning",
  timeline: [],
  resolved_at: null,
  opened_at: iso(REF - H),
  last_alert_at: iso(REF - H),
  ...over,
});

describe("percentChange", () => {
  it("rounds, and returns null when there is nothing to compare with", () => {
    expect(percentChange(52, 50)).toBe(4);
    expect(percentChange(1, 2)).toBe(-50);
    expect(percentChange(0, 0)).toBe(0);
    expect(percentChange(3, 0)).toBeNull();
    expect(percentChange(3, null)).toBeNull();
    expect(percentChange(null, 3)).toBeNull();
  });
});

describe("open incidents at the start of the period", () => {
  it("uses resolved_at, or the last timeline event for other closed statuses", () => {
    const at = REF - 7 * D;
    const old = { opened_at: iso(REF - 9 * D) };
    expect(wasOpenAt(inc(old), at)).toBe(true);
    expect(wasOpenAt(inc({ ...old, status: "resolved", resolved_at: iso(REF - 8 * D) }), at)).toBe(false);
    expect(wasOpenAt(inc({ ...old, status: "resolved", resolved_at: iso(REF - D) }), at)).toBe(true);
    const closedEarly = [{ at: iso(REF - 8 * D), kind: "x", message: "", alert_id: null }];
    expect(wasOpenAt(inc({ ...old, status: "failed", timeline: closedEarly }), at)).toBe(false);
    expect(wasOpenAt(inc({ opened_at: iso(REF - D) }), at)).toBe(false);
  });

  it("compares open and critical counts; no previous period for an infinite span", () => {
    const list = [inc({ severity: "critical", opened_at: iso(REF - 9 * D) }), inc({ severity: "critical" }), inc({})];
    const k = computeKpis(list, REF, 7 * D);
    expect(k.open).toEqual({ value: 3, prev: 1, pct: 200, isNew: false });
    expect(k.critical).toEqual({ value: 2, prev: 1, pct: 100, isNew: false });
    expect(computeKpis(list, REF, Infinity).open).toEqual({ value: 3, prev: null, pct: null, isNew: false });
  });

  it("MTTR: kỳ trước ít hơn 3 mẫu thì không so sánh, đủ mẫu thì có %", () => {
    const solved = (open: number, mins: number) => inc({ opened_at: iso(open), resolved_at: iso(open + mins * 60_000) });
    const cur = [solved(REF - 2 * D, 10), solved(REF - 3 * D, 20), solved(REF - 4 * D, 30)];
    const few = computeKpis([...cur, solved(REF - 9 * D, 0.01)], REF, 7 * D).mttr;
    expect([few.pct, few.prev, few.value]).toEqual([null, null, 20 * 60_000]);
    const enough = computeKpis([...cur, solved(REF - 9 * D, 10), solved(REF - 10 * D, 10), solved(REF - 11 * D, 10)], REF, 7 * D).mttr;
    expect([enough.prev, enough.pct]).toEqual([10 * 60_000, 100]);
  });
});

describe("computeTotalTrend", () => {
  const list = [inc({}), inc({ opened_at: iso(REF - 6.5 * D) }), inc({ opened_at: iso(REF - 8 * D) }), inc({ opened_at: iso(REF - 20 * D) })];

  it("7 days: 7 daily points and 7 labels, total = sum of points, compared with the previous 7 days", () => {
    const t = computeTotalTrend(list, REF, "7d");
    expect(t.points).toHaveLength(7);
    expect(t.ticks).toHaveLength(7);
    expect(new Set(t.ticks).size).toBe(7);
    expect(t.value).toBe(2);
    expect(t.points.reduce((s, p) => s + p.count, 0)).toBe(2);
    expect([t.prev, t.pct]).toEqual([1, 100]);
  });

  it("day points follow calendar days (local midnight), like the trend chart (G7-04)", () => {
    // Giờ địa phương: ref 15:00 ngày 07/12. Khung 24 giờ lùi từ ref sẽ gộp 06/12 23:00 vào cột "07/12".
    const ref = new Date(2026, 11, 7, 15).getTime();
    const at = (day: number, hour: number) => iso(new Date(2026, 11, day, hour).getTime());
    const t = computeTotalTrend([inc({ opened_at: at(6, 23) }), inc({ opened_at: at(7, 0) }), inc({ opened_at: at(7, 14) })], ref, "7d");
    expect(t.points.at(-1)).toEqual({ label: "07/12", count: 2 });
    expect(t.points.at(-2)).toEqual({ label: "06/12", count: 1 });
    expect(t.points[0].label).toBe("01/12");
    expect(t.value).toBe(3);
  });

  it("1 month: 30 daily points, exactly 4 date labels", () => {
    const t = computeTotalTrend(list, REF, "30d");
    expect(t.points).toHaveLength(30);
    expect(t.ticks).toHaveLength(4);
    expect(t.ticks[3]).toBe(t.points[29].label);
    expect([t.value, t.prev, t.pct, t.isNew]).toEqual([4, 0, null, true]);
  });

  it("24 hours: 24 hourly points, 5 labels, compared with the previous 24 hours", () => {
    const t = computeTotalTrend([...list, inc({ opened_at: iso(REF - 30 * H) })], REF, "24h");
    expect([t.points.length, t.ticks.length, t.unit]).toEqual([24, 5, "giờ"]);
    expect([t.value, t.prev, t.pct]).toEqual([1, 1, 0]);
  });

  it("all time: daily points from the first incident, total = every incident, no previous period", () => {
    const t = computeTotalTrend(list, REF, "all");
    // Incident đầu tiên cách ref đúng 20 ngày: 21 ngày lịch, tính cả ngày đó và hôm nay.
    expect(t.points).toHaveLength(21);
    expect([t.value, t.prev, t.pct, t.isNew]).toEqual([4, null, null, false]);
    expect(t.points.reduce((s, p) => s + p.count, 0)).toBe(4);
    expect(computeTotalTrend([], REF, "all").points).toHaveLength(7);
  });

  it("both periods empty → 0%, not new; current empty against data → -100%", () => {
    const empty = computeTotalTrend([], REF, "7d");
    expect([empty.pct, empty.isNew]).toEqual([0, false]);
    expect(computeTotalTrend([inc({ opened_at: iso(REF - 8 * D) })], REF, "7d").pct).toBe(-100);
  });
});

describe("axisTicks", () => {
  it("always gives 5 evenly spaced integer ticks covering the maximum", () => {
    expect(axisTicks(0)).toEqual([0, 1, 2, 3, 4]);
    expect(axisTicks(5)).toEqual([0, 2, 4, 6, 8]);
    expect(axisTicks(300)).toEqual([0, 75, 150, 225, 300]);
  });
});

describe("formatShortDuration", () => {
  it("keeps one unit", () => {
    expect(formatShortDuration(45_000)).toBe("45 giây");
    expect(formatShortDuration(78_000)).toBe("1.3 phút");
    expect(formatShortDuration(4.2 * H)).toBe("4.2 giờ");
    expect(formatShortDuration(36 * H)).toBe("1.5 ngày");
    expect(formatShortDuration(null)).toBe("—");
  });
});
