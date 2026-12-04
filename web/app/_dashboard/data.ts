// Số liệu Tổng quan — tính hoàn toàn từ GET /incidents (không có số liệu giả).
import { isOpenIncident, STATUS_LABEL } from "@/components/incident-display";
import type { Incident, IncidentStatus, Severity, TimelineEvent } from "@/lib/types";

import { computeAiQuality, computeTiming, type AiQuality, type Timing } from "./metrics";

export type RangeKey = "24h" | "7d" | "30d" | "all";

export const RANGE_LABEL: Record<RangeKey, string> = {
  "24h": "24 giờ qua",
  "7d": "7 ngày qua",
  "30d": "30 ngày qua",
  all: "Toàn bộ",
};

/** Nhãn ngắn cho tab biểu đồ / tiêu đề KPI, vd. "Resolved (7 ngày)". */
/** Cụm trạng ngữ cho câu mô tả: "trong 7 ngày qua", "từ trước tới nay" (thay cho kiểu "… · 7 ngày qua"). */
export function rangePhrase(label: string): string {
  return label === RANGE_LABEL.all ? "từ trước tới nay" : `trong ${label.toLowerCase()}`;
}

export const RANGE_SHORT: Record<RangeKey, string> = { "24h": "24h", "7d": "7 ngày", "30d": "30 ngày", all: "toàn bộ" };

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
export const RANGE_MS: Record<RangeKey, number> = { "24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, all: Infinity };

export const SEVERITY_RANK: Record<Severity, number> = { critical: 0, error: 1, warning: 2, info: 3 };
const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);

export interface ChartPoint {
  key: string;
  label: string;
  opened: number;
  resolved: number;
  /** Incident critical mở trong khoảng (theo mốc của biểu đồ). */
  critical: number;
  /** Incident mở trong khoảng hiện đang chờ duyệt (theo mốc của biểu đồ). */
  awaiting: number;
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
  bySeverity: Record<Severity, number>;
  /** Số incident service này là nguyên nhân gốc (root_cause). */
  asRoot: number;
  /** Số incident service này chỉ bị ảnh hưởng (có trong services nhưng không phải root_cause). */
  asAffected: number;
}

export interface ActivityItem {
  incidentId: string;
  severity: Severity;
  event: TimelineEvent;
}

export interface DashboardStats {
  /** Mốc "bây giờ" dùng để tính: max(đồng hồ máy, sự kiện mới nhất) — tránh lệch giờ giữa máy và backend. */
  ref: number;
  newCount: number;
  prevNewCount: number | null;
  openCount: number;
  openCritical: number;
  awaiting: number;
  resolvedCount: number;
  prevResolvedCount: number | null;
  chart: ChartPoint[];
  pipeline: PipelineStage[];
  inRangeTotal: number;
  topServices: ServiceStat[];
  pendingApprovals: Incident[];
  activity: ActivityItem[];
  /** MTTR / MTTD-AI trong kỳ và kỳ trước (metrics.ts). */
  timing: Timing;
  /** Tỉ lệ confidence của chẩn đoán AI trong kỳ. */
  ai: AiQuality;
  /** Hàng đợi cần phân loại (SRE): New / Diagnosing / Uncertain, nặng trước, mới trước. */
  triage: Incident[];
  /** Incident chưa xử lý có sự kiện proposal_created — ứng viên có đề xuất nháp / hết hạn để SRE gửi duyệt. */
  draftCandidates: Incident[];
}

const pad = (n: number) => n.toString().padStart(2, "0");
const TRIAGE: IncidentStatus[] = ["new", "diagnosing", "uncertain"];

/**
 * Cột của biểu đồ phủ ĐÚNG khoảng [start, end] mà các thẻ / phân bố dùng (start = ref − kỳ): cột đầu là giờ / ngày chứa
 * `start` (kể cả khi chỉ nằm trong kỳ một phần) → "7 ngày qua" có thể ra 8 cột, "24 giờ qua" 25 cột. Trước đây cột đầu
 * bị bỏ nên incident đầu kỳ được đếm ở thẻ mà không hiện trên biểu đồ.
 */
function buckets(range: RangeKey, start: number, end: number): { start: number; size: number; label: (t: number) => string }[] {
  if (range === "24h") {
    const first = Math.floor(start / HOUR) * HOUR;
    const count = Math.floor((end - first) / HOUR) + 1;
    return Array.from({ length: count }, (_, i) => ({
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
  const days = Math.max(1, Math.round((last - dayStart(start)) / DAY) + 1);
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

// Nhóm một trạng thái dùng đúng nhãn enum (STATUS_LABEL, spec F5); nhóm gộp nhiều trạng thái giữ tên nhóm.
const PIPELINE: Omit<PipelineStage, "count">[] = [
  { key: "triage", label: "Đang xử lý", statuses: ["new", "diagnosing"] },
  { key: "uncertain", label: STATUS_LABEL.uncertain, statuses: ["uncertain"] },
  { key: "awaiting", label: STATUS_LABEL.awaiting_approval, statuses: ["awaiting_approval"] },
  { key: "executing", label: STATUS_LABEL.executing, statuses: ["executing"] },
  { key: "resolved", label: STATUS_LABEL.resolved, statuses: ["resolved"] },
  { key: "closed", label: "Thất bại / Đóng", statuses: ["failed", "rejected", "expired"] },
];

export function computeDashboard(incidents: Incident[], range: RangeKey, now: number): DashboardStats {
  const latest = incidents.reduce((m, i) => Math.max(m, ts(i.last_alert_at) || 0, ts(i.opened_at) || 0, ts(i.resolved_at) || 0), 0);
  const ref = Math.max(now, latest);
  const span = RANGE_MS[range];
  const from = ref - span;
  const finite = Number.isFinite(span);
  const inRange = incidents.filter((i) => ts(i.opened_at) >= from);
  const prev = finite ? incidents.filter((i) => ts(i.opened_at) >= from - span && ts(i.opened_at) < from) : null;

  const open = incidents.filter(isOpenIncident);
  const resolved = incidents.filter((i) => i.resolved_at && ts(i.resolved_at) >= from);
  const prevResolved = finite ? incidents.filter((i) => ts(i.resolved_at) >= from - span && ts(i.resolved_at) < from) : null;

  const earliest = inRange.reduce((m, i) => Math.min(m, ts(i.opened_at)), ref);
  const chart = buckets(range, finite ? from : earliest, ref).map((b) => {
    const opened = incidents.filter((i) => ts(i.opened_at) >= b.start && ts(i.opened_at) < b.start + b.size);
    return {
      key: String(b.start),
      label: b.label(b.start),
      opened: opened.length,
      resolved: incidents.filter((i) => ts(i.resolved_at) >= b.start && ts(i.resolved_at) < b.start + b.size).length,
      critical: opened.filter((i) => i.severity === "critical").length,
      awaiting: opened.filter((i) => i.status === "awaiting_approval").length,
    };
  });

  const svc = new Map<string, ServiceStat>();
  for (const i of inRange) {
    for (const name of new Set([...i.services, ...(i.root_cause ? [i.root_cause] : [])])) {
      const s = svc.get(name) ?? { service: name, incidents: 0, bySeverity: { critical: 0, error: 0, warning: 0, info: 0 }, asRoot: 0, asAffected: 0 };
      s.incidents += 1;
      s.bySeverity[i.severity] += 1;
      if (i.root_cause === name) s.asRoot += 1;
      else s.asAffected += 1;
      svc.set(name, s);
    }
  }

  const bySeverityThenNewest = (a: Incident, b: Incident) =>
    SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] || ts(b.opened_at) - ts(a.opened_at);

  return {
    ref,
    timing: computeTiming(incidents, ref, span),
    ai: computeAiQuality(incidents, ref, span),
    triage: incidents.filter((i) => TRIAGE.includes(i.status)).sort(bySeverityThenNewest),
    draftCandidates: incidents.filter((i) => i.status !== "resolved" && i.timeline.some((e) => e.kind === "proposal_created")),
    newCount: inRange.length,
    prevNewCount: prev ? prev.length : null,
    openCount: open.length,
    openCritical: open.filter((i) => i.severity === "critical").length,
    awaiting: incidents.filter((i) => i.status === "awaiting_approval").length,
    resolvedCount: resolved.length,
    prevResolvedCount: prevResolved ? prevResolved.length : null,
    chart,
    pipeline: PIPELINE.map((p) => ({ ...p, count: inRange.filter((i) => p.statuses.includes(i.status)).length })),
    inRangeTotal: inRange.length,
    // Hiện đủ mọi service / sự kiện trong khoảng đã chọn (không cắt, không cuộn trong khối).
    topServices: [...svc.values()].sort((a, b) => b.incidents - a.incidents || b.bySeverity.critical - a.bySeverity.critical),
    pendingApprovals: incidents
      .filter((i) => i.status === "awaiting_approval")
      .sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] || ts(b.opened_at) - ts(a.opened_at)),
    activity: incidents
      .flatMap((i) => i.timeline.map((event) => ({ incidentId: i.id, severity: i.severity, event })))
      .filter((a) => ts(a.event.at) >= from)
      .sort((a, b) => ts(b.event.at) - ts(a.event.at)),
  };
}
