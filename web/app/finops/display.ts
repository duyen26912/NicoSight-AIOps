// Phần tính và định dạng số của trang FinOps (G5-10): hàm thuần, test ở finops.test.ts.
import type { DayUsage, FinOpsSummary, UsageComponent, UsageGroup, UsageTotals } from "@/lib/types";

export const RANGE_DAYS = [1, 7, 30] as const;
export type RangeDays = (typeof RANGE_DAYS)[number];
export const DEFAULT_DAYS: RangeDays = 7;

export const RANGE_LABEL: Record<`${RangeDays}`, string> = {
  "1": "Hôm nay",
  "7": "7 ngày qua",
  "30": "30 ngày qua",
};

/** `?days=` trên URL; giá trị lạ → mặc định 7 ngày. */
export function parseDays(value: string | null | undefined): RangeDays {
  const n = Number(value);
  return RANGE_DAYS.find((d) => d === n) ?? DEFAULT_DAYS;
}

export const COMPONENTS: UsageComponent[] = ["rca", "chat", "ingest", "other"];

export const COMPONENT_LABEL: Record<UsageComponent, string> = {
  rca: "RCA",
  chat: "Chat",
  ingest: "Nạp tri thức",
  other: "Khác",
};

export const COMPONENT_COLOR: Record<UsageComponent, string> = {
  rca: "var(--chart-1)",
  chat: "var(--success)",
  ingest: "var(--warning)",
  other: "var(--muted-foreground)",
};

const KIND_LABEL: Record<string, string> = { llm: "LLM", embedding: "Embedding" };

export function componentLabel(key: string): string {
  return COMPONENT_LABEL[key as UsageComponent] ?? key;
}

export function kindLabel(key: string): string {
  return KIND_LABEL[key] ?? key;
}

/** Chi phí LLM thường rất nhỏ: càng nhỏ càng giữ nhiều chữ số, không làm tròn thành $0.00. */
export function formatUsd(value: number): string {
  if (!Number.isFinite(value)) return "—";
  if (value === 0) return "$0";
  if (value < 0.000001) return "< $0.000001";
  const digits = value >= 1 ? 2 : value >= 0.001 ? 4 : 6;
  return `$${value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

export function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

export function formatMs(ms: number): string {
  if (!Number.isFinite(ms)) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

/** Tỉ số 0–1 → phần trăm; số dương rất nhỏ không hiện thành 0%. */
export function formatPercent(ratio: number): string {
  if (!Number.isFinite(ratio)) return "—";
  if (ratio === 0) return "0%";
  const pct = ratio * 100;
  if (pct < 0.01) return "< 0.01%";
  return `${Number(pct.toFixed(pct < 1 ? 2 : 1))}%`;
}

/** "2026-11-26" → "26/11". Cắt chuỗi, không qua Date: ngày đã là giờ địa phương của backend. */
export function formatDay(date: string): string {
  const [, month, day] = date.split("-");
  return month && day ? `${day}/${month}` : date;
}

export function totalTokens(t: UsageTotals): number {
  return t.input_tokens + t.output_tokens; // cached_input_tokens đã nằm trong input_tokens
}

export function share(part: number, total: number): number {
  return total > 0 ? Math.min(part / total, 1) : 0;
}

export function byCostDesc(groups: UsageGroup[]): UsageGroup[] {
  return [...groups].sort((a, b) => b.cost_usd - a.cost_usd || a.key.localeCompare(b.key));
}

export type DayPoint = { label: string; total: number } & Record<UsageComponent, number>;

export function dayPoints(days: DayUsage[]): DayPoint[] {
  return days.map((d) => ({
    label: formatDay(d.date),
    total: d.cost_usd,
    rca: d.by_component.rca ?? 0,
    chat: d.by_component.chat ?? 0,
    ingest: d.by_component.ingest ?? 0,
    other: d.by_component.other ?? 0,
  }));
}

export interface DailyBudgetView {
  budget: number;
  maxDay: number;
  overDays: number;
  /** Vẽ đường ngân sách chỉ khi cột còn đọc được (ngân sách không quá 4 lần ngày cao nhất). */
  showLine: boolean;
}

/** null = không đặt ngân sách (LLM_DAILY_BUDGET_USD = 0). */
export function dailyBudgetView(s: Pick<FinOpsSummary, "budget" | "by_day">): DailyBudgetView | null {
  const budget = s.budget.daily_budget_usd;
  if (budget <= 0) return null;
  const maxDay = Math.max(0, ...s.by_day.map((d) => d.cost_usd));
  return {
    budget,
    maxDay,
    overDays: s.by_day.filter((d) => d.cost_usd > budget).length,
    showLine: maxDay > 0 && budget <= maxDay * 4,
  };
}

// ---------- mock ----------
const DAY_MS = 86_400_000;
const NO_SAMPLES = { count: 0, p50: 0, p90: 0, max: 0 };

function sumTotals(groups: UsageTotals[]): UsageTotals {
  const zero: UsageTotals = { cost_usd: 0, calls: 0, failed_calls: 0, input_tokens: 0, cached_input_tokens: 0, output_tokens: 0 };
  return groups.reduce<UsageTotals>(
    (sum, g) => ({
      cost_usd: sum.cost_usd + g.cost_usd,
      calls: sum.calls + g.calls,
      failed_calls: sum.failed_calls + g.failed_calls,
      input_tokens: sum.input_tokens + g.input_tokens,
      cached_input_tokens: sum.cached_input_tokens + g.cached_input_tokens,
      output_tokens: sum.output_tokens + g.output_tokens,
    }),
    zero,
  );
}

/** Mock có 7 ngày: 30 ngày = thêm ngày trống phía trước; hôm nay = chỉ giữ thành phần có gọi trong ngày cuối. */
export function mockSummary(source: FinOpsSummary, days: RangeDays): FinOpsSummary {
  const s = structuredClone(source);
  if (days >= s.by_day.length) {
    const first = Date.parse(`${s.by_day[0].date}T00:00:00Z`);
    const missing = days - s.by_day.length;
    const empty = Array.from({ length: missing }, (_, i) => ({
      date: new Date(first - (missing - i) * DAY_MS).toISOString().slice(0, 10),
      cost_usd: 0,
      calls: 0,
      by_component: {},
    }));
    return { ...s, days, by_day: [...empty, ...s.by_day] };
  }
  const by_day = s.by_day.slice(-days);
  const used = new Set(by_day.flatMap((d) => Object.keys(d.by_component)));
  const by_component = s.by_component.filter((g) => used.has(g.key));
  const totals = sumTotals(by_component);
  return {
    ...s,
    days,
    by_day,
    by_component,
    totals,
    by_kind: [{ key: "llm", ...totals }],
    by_model: [{ key: "gpt-6-luna", ...totals }],
    top_incidents: used.has("rca") ? s.top_incidents : [],
    chat_by_user: used.has("chat") ? s.chat_by_user : [],
    per_incident_usd: used.has("rca") ? s.per_incident_usd : NO_SAMPLES,
    per_chat_question_usd: used.has("chat") ? s.per_chat_question_usd : NO_SAMPLES,
  };
}
