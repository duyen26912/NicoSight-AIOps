// Phần tính / định dạng số của trang FinOps (G5-10).
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";

import {
  byCostDesc,
  dailyBudgetView,
  dayPoints,
  formatCount,
  formatDay,
  formatMs,
  formatPercent,
  formatUsd,
  mockSummary,
  parseDays,
  share,
  totalTokens,
} from "./display";

const s = mocks.finops;

describe("định dạng số", () => {
  it("giữ chữ số cho chi phí nhỏ", () => {
    expect(formatUsd(0)).toBe("$0");
    expect(formatUsd(2)).toBe("$2.00");
    expect(formatUsd(1234.5)).toBe("$1,234.50");
    expect(formatUsd(0.020803)).toBe("$0.0208");
    expect(formatUsd(0.0007)).toBe("$0.000700");
    expect(formatUsd(0.0000001)).toBe("< $0.000001");
    expect(formatUsd(Number.NaN)).toBe("—");
  });

  it("phần trăm, độ trễ, token, ngày", () => {
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(0.0045)).toBe("0.45%");
    expect(formatPercent(0.00001)).toBe("< 0.01%");
    expect(formatPercent(0.5337)).toBe("53.4%");
    expect(formatPercent(1.2)).toBe("120%");
    expect(formatMs(850)).toBe("850 ms");
    expect(formatMs(6500)).toBe("6.5 s");
    expect(formatCount(162567)).toBe("162,567");
    expect(formatDay("2026-11-26")).toBe("26/11");
  });
});

describe("phần tính", () => {
  it("khoảng thời gian trên URL", () => {
    expect(parseDays("1")).toBe(1);
    expect(parseDays("30")).toBe(30);
    expect(parseDays(null)).toBe(7);
    expect(parseDays("14")).toBe(7);
  });

  it("token, tỉ trọng, thứ tự theo chi phí", () => {
    expect(totalTokens(s.totals)).toBe(162567 + 9560);
    expect(share(1, 4)).toBe(0.25);
    expect(share(1, 0)).toBe(0);
    expect(byCostDesc(s.by_component).map((g) => g.key)).toEqual(["rca", "chat", "ingest"]);
  });

  it("điểm biểu đồ điền 0 cho thành phần không gọi", () => {
    const [first, second] = dayPoints(s.by_day);
    expect(first).toMatchObject({ label: "20/11", rca: 0.003001, ingest: 0.0007, chat: 0, other: 0 });
    expect(second.total).toBe(0);
  });

  it("đường ngân sách chỉ vẽ khi thang đo còn đọc được", () => {
    expect(dailyBudgetView(s)).toMatchObject({ budget: 2, overDays: 0, showLine: false });
    const tight = { ...s, budget: { ...s.budget, daily_budget_usd: 0.005 } };
    expect(dailyBudgetView(tight)).toMatchObject({ overDays: 1, showLine: true });
    expect(dailyBudgetView({ ...s, budget: { ...s.budget, daily_budget_usd: 0 } })).toBeNull();
  });
});

describe("mock theo khoảng", () => {
  it("30 ngày: thêm ngày trống phía trước, liên tục", () => {
    const m = mockSummary(s, 30);
    expect(m.by_day).toHaveLength(30);
    expect(m.by_day[22].date).toBe("2026-11-19");
    expect(m.by_day[23]).toEqual(s.by_day[0]);
    expect(m.totals).toEqual(s.totals);
  });

  it("hôm nay: tổng khớp ngày cuối", () => {
    const m = mockSummary(s, 1);
    expect(m.by_day).toHaveLength(1);
    expect(m.totals.cost_usd).toBeCloseTo(m.by_day[0].cost_usd);
    expect(m.totals.calls).toBe(m.by_day[0].calls);
  });
});
