// Số liệu khu KPI của Tổng quan, tính hoàn toàn từ GET /incidents. Thuần, có unit test.
// Mọi so sánh dùng hai kỳ DÀI BẰNG NHAU: [ref − span, ref] và kỳ liền trước. Không tính được → null, không tự bịa.
import { isOpenIncident } from "@/components/incident-display";
import type { Incident } from "@/lib/types";

import { computeTiming } from "./metrics";

const DAY = 86_400_000;
const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);

export type TotalRange = "7d" | "30d";
export const TOTAL_RANGE_LABEL: Record<TotalRange, string> = { "7d": "7 ngày qua", "30d": "30 ngày qua" };
const TOTAL_DAYS: Record<TotalRange, number> = { "7d": 7, "30d": 30 };
/** Số mốc ngày trên trục ngang. */
const TOTAL_TICKS: Record<TotalRange, number> = { "7d": 7, "30d": 4 };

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
    mttr: compared(t.mttrMs, t.prevMttrMs),
    mttd: compared(t.mttdMs, t.prevMttdMs),
  };
}

export interface TotalPoint {
  /** Ngày (dd/mm) mà khung 24 giờ kết thúc. */
  label: string;
  count: number;
}

export interface TotalTrend extends Compared {
  value: number;
  points: TotalPoint[];
  ticks: string[];
}

const dayLabel = (t: number) => {
  const d = new Date(t);
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
};

/** Incident mở trong kỳ, chia thành các khung 24 giờ lùi từ `ref` → tổng các điểm đúng bằng con số lớn. */
export function computeTotalTrend(incidents: Incident[], ref: number, range: TotalRange): TotalTrend {
  const days = TOTAL_DAYS[range];
  const from = ref - days * DAY;
  const opened = incidents.map((i) => ts(i.opened_at)).filter(Number.isFinite);
  const points = Array.from({ length: days }, (_, k) => ({ label: dayLabel(ref - (days - 1 - k) * DAY), count: 0 }));
  let value = 0;
  let prev = 0;
  for (const t of opened) {
    if (t >= from && t <= ref) {
      points[Math.min(days - 1, Math.floor((t - from) / DAY))].count += 1;
      value += 1;
    } else if (t >= from - days * DAY && t < from) prev += 1;
  }
  const n = TOTAL_TICKS[range];
  const ticks = Array.from({ length: n }, (_, i) => points[Math.round((i * (days - 1)) / (n - 1))].label);
  return { ...compared(value, prev), value, points, ticks };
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
