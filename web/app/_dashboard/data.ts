// Số liệu Tổng quan — tính hoàn toàn từ GET /incidents (không có số liệu giả).
import { affectedServices, isOpenIncident } from "@/components/incident-display";
import type { Incident, IncidentStatus, Severity, TimelineEvent } from "@/lib/types";

export type RangeKey = "24h" | "7d" | "30d" | "all";

export const RANGE_LABEL: Record<RangeKey, string> = {
  "24h": "24 giờ qua",
  "7d": "7 ngày qua",
  "30d": "30 ngày qua",
  all: "Toàn bộ",
};

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const RANGE_MS: Record<RangeKey, number> = { "24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, all: Infinity };

const SEVERITY_RANK: Record<Severity, number> = { critical: 0, error: 1, warning: 2, info: 3 };
const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);

export interface ChartPoint {
  key: string;
  label: string;
  opened: number;
  resolved: number;
}

export interface PipelineStage {
  key: string;
  label: string;
  statuses: IncidentStatus[];
  count: number;
}

export interface ServiceStat {
  service: string;
  incidents: number;
  rootCause: number;
  critical: number;
}

export interface ActivityItem {
  incidentId: string;
  event: TimelineEvent;
}

export interface DashboardStats {
  /** Mốc "bây giờ" dùng để tính: max(đồng hồ máy, sự kiện mới nhất) — tránh lệch giờ giữa máy và backend. */
  ref: number;
  newCount: number;
  prevNewCount: number | null;
  open: Incident[];
  openCritical: number;
  awaiting: number;
  resolvedCount: number;
  mttrMinutes: number | null;
  affectedServices: string[];
  chart: ChartPoint[];
  pipeline: PipelineStage[];
  inRangeTotal: number;
  topServices: ServiceStat[];
  actionItems: Incident[];
  activity: ActivityItem[];
}

const pad = (n: number) => n.toString().padStart(2, "0");

function buckets(range: RangeKey, start: number, end: number): { start: number; size: number; label: (t: number) => string }[] {
  if (range === "24h") {
    const first = Math.floor((end - DAY) / HOUR) * HOUR + HOUR;
    return Array.from({ length: 24 }, (_, i) => ({
      start: first + i * HOUR,
      size: HOUR,
      label: (t: number) => `${pad(new Date(t).getHours())}:00`,
    }));
  }
  const dayStart = (t: number) => {
    const d = new Date(t);
    d.setHours(0, 0, 0, 0);
    return d.getTime();
  };
  const last = dayStart(end);
  const days = range === "7d" ? 7 : range === "30d" ? 30 : Math.max(1, Math.round((last - dayStart(start)) / DAY) + 1);
  // "Toàn bộ" dài quá 60 ngày → gom theo tuần cho biểu đồ dễ đọc.
  const size = days > 60 ? 7 * DAY : DAY;
  const count = Math.ceil(days / (size / DAY));
  return Array.from({ length: count }, (_, i) => ({
    start: last - (count - 1 - i) * size,
    size,
    label: (t: number) => {
      const d = new Date(t);
      return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}`;
    },
  }));
}

const PIPELINE: Omit<PipelineStage, "count">[] = [
  { key: "triage", label: "Mới / đang chẩn đoán", statuses: ["new", "diagnosing"] },
  { key: "uncertain", label: "AI không chắc", statuses: ["uncertain"] },
  { key: "awaiting", label: "Chờ duyệt", statuses: ["awaiting_approval"] },
  { key: "executing", label: "Đang thực thi", statuses: ["executing"] },
  { key: "resolved", label: "Đã xử lý", statuses: ["resolved"] },
  { key: "closed", label: "Thất bại / từ chối / hết hạn", statuses: ["failed", "rejected", "expired"] },
];

export function computeDashboard(incidents: Incident[], range: RangeKey, now: number): DashboardStats {
  const latest = incidents.reduce((m, i) => Math.max(m, ts(i.last_alert_at) || 0, ts(i.opened_at) || 0, ts(i.resolved_at) || 0), 0);
  const ref = Math.max(now, latest);
  const span = RANGE_MS[range];
  const from = ref - span;
  const inRange = incidents.filter((i) => ts(i.opened_at) >= from);
  const prev = Number.isFinite(span) ? incidents.filter((i) => ts(i.opened_at) >= from - span && ts(i.opened_at) < from) : null;

  const open = incidents.filter(isOpenIncident);
  const resolved = incidents.filter((i) => i.resolved_at && ts(i.resolved_at) >= from);
  const durations = resolved.map((i) => ts(i.resolved_at) - ts(i.opened_at)).filter((d) => Number.isFinite(d) && d >= 0);

  const earliest = inRange.reduce((m, i) => Math.min(m, ts(i.opened_at)), ref);
  const chart = buckets(range, earliest, ref).map((b) => ({
    key: String(b.start),
    label: b.label(b.start),
    opened: incidents.filter((i) => ts(i.opened_at) >= b.start && ts(i.opened_at) < b.start + b.size).length,
    resolved: incidents.filter((i) => ts(i.resolved_at) >= b.start && ts(i.resolved_at) < b.start + b.size).length,
  }));

  const svc = new Map<string, ServiceStat>();
  const bump = (name: string) => {
    const s = svc.get(name) ?? { service: name, incidents: 0, rootCause: 0, critical: 0 };
    svc.set(name, s);
    return s;
  };
  for (const i of inRange) {
    for (const name of new Set([...i.services, ...(i.root_cause ? [i.root_cause] : [])])) {
      const s = bump(name);
      s.incidents += 1;
      if (i.severity === "critical") s.critical += 1;
    }
    if (i.root_cause) bump(i.root_cause).rootCause += 1;
  }

  const actionItems = incidents
    .filter((i) => i.status === "awaiting_approval" || i.status === "uncertain" || i.status === "failed")
    .sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] || ts(b.opened_at) - ts(a.opened_at));

  const activity = incidents
    .flatMap((i) => i.timeline.map((event) => ({ incidentId: i.id, event })))
    .sort((a, b) => ts(b.event.at) - ts(a.event.at));

  return {
    ref,
    newCount: inRange.length,
    prevNewCount: prev ? prev.length : null,
    open,
    openCritical: open.filter((i) => i.severity === "critical").length,
    awaiting: incidents.filter((i) => i.status === "awaiting_approval").length,
    resolvedCount: resolved.length,
    mttrMinutes: durations.length ? Math.round(durations.reduce((a, b) => a + b, 0) / durations.length / 60_000) : null,
    affectedServices: affectedServices(open),
    chart,
    pipeline: PIPELINE.map((p) => ({ ...p, count: inRange.filter((i) => p.statuses.includes(i.status)).length })),
    inRangeTotal: inRange.length,
    topServices: [...svc.values()].sort((a, b) => b.incidents - a.incidents || b.rootCause - a.rootCause).slice(0, 5),
    actionItems,
    activity,
  };
}
