// Số liệu khu KPI của Tổng quan, tính hoàn toàn từ GET /incidents. Thuần, có unit test.
// Mọi so sánh dùng hai kỳ DÀI BẰNG NHAU: [ref − span, ref] và kỳ liền trước. Không tính được → null, không tự bịa.
import { isOpenIncident } from "@/components/incident-display";
import type { Incident } from "@/lib/types";

import { computeTiming } from "./metrics";

const DAY = 86_400_000;
const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);

export type TotalRange = "24h" | "7d" | "30d" | "all";
export const TOTAL_RANGE_LABEL: Record<TotalRange, string> = { "24h": "24 giờ qua", "7d": "7 ngày qua", "30d": "30 ngày qua", all: "Toàn bộ" };
const HOUR = 3_600_000;
/** Độ dài mỗi cột (24h: theo giờ, còn lại: theo ngày) và số mốc ngày/giờ trên trục ngang. */
const TOTAL_TICKS: Record<TotalRange, number> = { "24h": 5, "7d": 7, "30d": 4, all: 4 };
/** "Toàn bộ" tối đa 90 cột ngày gần nhất để biểu đồ không quá dày. */
const ALL_MAX_DAYS = 90;

/** % thay đổi, làm tròn số nguyên. Kỳ trước bằng 0 mà kỳ này khác 0 → không có tỉ lệ (null). */
export function percentChange(cur: number | null, prev: number | null): number | null {
  if (cur === null || prev === null) return null;
  if (prev === 0) return cur === 0 ? 0 : null;
  return Math.round(((cur - prev) / prev) * 100);
}

export interface Compared {
  value: number | null;
  prev: number | null;
  pct: number | null;
  /** Kỳ trước bằng 0 mà kỳ này lớn hơn 0: tăng mới, không có tỉ lệ. */
  isNew: boolean;
}

const compared = (value: number | null, prev: number | null): Compared => ({
  value,
  prev,
  pct: percentChange(value, prev),
  isNew: prev === 0 && value !== null && value > 0,
});

/**
 * Incident còn mở tại thời điểm `at`. Backend không lưu ảnh chụp lịch sử nên suy từ mốc thời gian:
 * đã đóng lúc resolved_at; failed / rejected / expired (không có resolved_at) lấy sự kiện cuối trong timeline.
 */
export function wasOpenAt(i: Incident, at: number): boolean {
  if (!(ts(i.opened_at) <= at)) return false;
  if (isOpenIncident(i)) return true;
  const events = i.timeline.map((e) => ts(e.at)).filter(Number.isFinite);
  const closedAt = ts(i.resolved_at) || (events.length ? Math.max(...events) : ts(i.last_alert_at));
  return closedAt > at;
}

export interface Kpis {
  critical: Compared;
  open: Compared;
  /** Mili giây. */
  mttr: Compared;
  mttd: Compared;
}

/** Kỳ trước ít hơn số mẫu này thì trung bình quá nhiễu: không so sánh (huy hiệu "—"), chỉ hiện số tuyệt đối. */
export const MIN_PREV_SAMPLES = 3;
const prevIfEnough = (prev: number | null, n: number) => (n >= MIN_PREV_SAMPLES ? prev : null);

/** `span` = độ dài kỳ so sánh (Infinity = toàn bộ, khi đó không có kỳ trước). */
export function computeKpis(incidents: Incident[], ref: number, span: number): Kpis {
  const finite = Number.isFinite(span);
  const open = incidents.filter(isOpenIncident);
  const before = finite ? incidents.filter((i) => wasOpenAt(i, ref - span)) : null;
  const critical = (list: Incident[]) => list.filter((i) => i.severity === "critical").length;
  const t = computeTiming(incidents, ref, span);
  return {
    critical: compared(critical(open), before ? critical(before) : null),
    open: compared(open.length, before ? before.length : null),
    mttr: compared(t.mttrMs, prevIfEnough(t.prevMttrMs, t.prevResolvedN)),
    mttd: compared(t.mttdMs, prevIfEnough(t.prevMttdMs, t.prevDiagnosedN)),
  };
}

export interface TotalPoint {
  /** Ngày lịch (dd/mm) của cột, hoặc giờ (HHh) khi kỳ là 24 giờ. */
  label: string;
  count: number;
}

export interface TotalTrend extends Compared {
  value: number;
  points: TotalPoint[];
  ticks: string[];
  /** Mỗi điểm là một giờ hay một ngày (24 giờ). */
  unit: "giờ" | "ngày";
  /** Mốc bắt đầu kỳ (ms). Thẻ Chất lượng AI dùng chung mốc này để hai thẻ đếm cùng một tập incident (G7-04). */
  from: number;
}

const pad = (n: number) => String(n).padStart(2, "0");
const dayLabel = (t: number) => {
  const d = new Date(t);
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}`;
};
const hourLabel = (t: number) => `${pad(new Date(t).getHours())}h`;
const startOfDay = (t: number) => {
  const d = new Date(t);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
};

/**
 * Incident mở trong kỳ, chia thành các cột (24h: 24 khung 1 giờ lùi từ `ref`; còn lại: ngày lịch, cột cuối là hôm nay)
 * → tổng các điểm đúng bằng con số lớn. "Toàn bộ" không có kỳ trước nên không có tỉ lệ.
 */
export function computeTotalTrend(incidents: Incident[], ref: number, range: TotalRange): TotalTrend {
  const opened = incidents.map((i) => ts(i.opened_at)).filter((t) => Number.isFinite(t) && t <= ref);
  const unitMs = range === "24h" ? HOUR : DAY;
  let n: number;
  if (range === "all") {
    const first = opened.length ? Math.min(...opened) : ref;
    // Số ngày lịch từ ngày của incident đầu tiên tới hôm nay (tính cả hai đầu).
    n = Math.min(ALL_MAX_DAYS, Math.max(7, Math.round((startOfDay(ref) - startOfDay(first)) / DAY) + 1));
  } else n = range === "24h" ? 24 : range === "7d" ? 7 : 30;
  // 24h: khung 1 giờ lùi từ ref. Còn lại (G7-04): ngày lịch theo giờ máy, từ 0h, cột cuối là hôm nay (tới ref), giống
  // biểu đồ Xu hướng sự cố; trước đây là khung 24 giờ lùi từ ref nên cột "07/12" gộp cả tối 06/12.
  const from = range === "24h" ? ref - n * unitMs : startOfDay(ref) - (n - 1) * DAY;
  const label = range === "24h" ? hourLabel : dayLabel;
  const points = Array.from({ length: n }, (_, k) => ({ label: label(range === "24h" ? ref - (n - 1 - k) * unitMs : from + k * DAY), count: 0 }));
  let value = 0;
  let prev = 0;
  for (const t of opened) {
    if (t >= from) {
      points[Math.min(n - 1, Math.floor((t - from) / unitMs))].count += 1;
      value += 1;
    } else if (range !== "all" && t >= from - n * unitMs) prev += 1;
  }
  // Nhãn giờ lặp lại (vd. "07h" ở hai đầu) nên chọn mốc theo vị trí, mỗi vị trí một mốc.
  const k = Math.min(TOTAL_TICKS[range], n);
  const idx = Array.from(new Set(Array.from({ length: k }, (_, i) => Math.round((i * (n - 1)) / Math.max(1, k - 1)))));
  const ticks = idx.map((i) => points[i].label);
  return { ...compared(value, range === "all" ? null : prev), value, points, ticks, unit: range === "24h" ? "giờ" : "ngày", from };
}

/** Đúng 5 mốc trục dọc, cách đều, số nguyên: 0–4 hoặc bội của 4 đủ chứa `max`. */
export function axisTicks(max: number): number[] {
  const step = Math.max(1, Math.ceil(max / 4));
  return [0, 1, 2, 3, 4].map((i) => i * step);
}

/** Thời lượng gọn một đơn vị cho số lớn: "45 giây", "1.3 phút", "4.2 giờ", "1.5 ngày"; null → "—". */
export function formatShortDuration(ms: number | null): string {
  if (ms === null || !Number.isFinite(ms)) return "—";
  const s = ms / 1000;
  if (Math.round(s) < 60) return `${Math.round(s)} giây`;
  const one = (x: number) => Math.round(x * 10) / 10;
  if (one(s / 60) < 60) return `${one(s / 60)} phút`;
  if (one(s / 3600) < 24) return `${one(s / 3600)} giờ`;
  return `${one(s / 86400)} ngày`;
}
