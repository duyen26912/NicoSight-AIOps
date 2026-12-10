// Chỉ số bổ sung cho Tổng quan (benchmark: PagerDuty Analytics, Langfuse, SAP Fiori Worklist). Thuần, có unit test.
// Chỉ dùng trường API có thật; thiếu dữ liệu → null (UI hiện "—"), không bao giờ tự thành 0.
import type { Confidence, Incident, IncidentDetail, IncidentListItem, Proposal } from "@/lib/types";

const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);

export function mean(xs: number[]): number | null {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}

/** Thời điểm AI chẩn đoán xong lần đầu (sự kiện timeline `rca_completed`), null nếu chưa có. */
export function firstRcaAt(i: Incident): number | null {
  const t = i.timeline.filter((e) => e.kind === "rca_completed").map((e) => ts(e.at)).filter(Number.isFinite);
  return t.length ? Math.min(...t) : null;
}

export interface Timing {
  /** MTTR = trung bình (resolved_at − opened_at) của incident xử lý xong trong kỳ. */
  mttrMs: number | null;
  prevMttrMs: number | null;
  resolvedN: number;
  /** Số mẫu của kỳ trước, để biết có đủ tin cậy để so sánh không. */
  prevResolvedN: number;
  /** MTTD-AI = trung bình (rca_completed đầu tiên − opened_at) của incident mở trong kỳ đã được chẩn đoán. */
  mttdMs: number | null;
  prevMttdMs: number | null;
  diagnosedN: number;
  prevDiagnosedN: number;
}

function resolveDurations(incidents: Incident[], from: number, to: number): number[] {
  return incidents
    .filter((i) => ts(i.resolved_at) >= from && ts(i.resolved_at) < to)
    .map((i) => ts(i.resolved_at) - ts(i.opened_at))
    .filter((d) => Number.isFinite(d) && d >= 0);
}

function diagnoseDurations(incidents: Incident[], from: number, to: number): number[] {
  return incidents
    .filter((i) => ts(i.opened_at) >= from && ts(i.opened_at) < to)
    .map((i) => {
      const rca = firstRcaAt(i);
      return rca === null ? NaN : rca - ts(i.opened_at);
    })
    .filter((d) => Number.isFinite(d) && d >= 0);
}

/** `span` = độ dài kỳ (Infinity = toàn bộ, khi đó không có kỳ trước). Khoảng [ref − span, ref]. */
export function computeTiming(incidents: Incident[], ref: number, span: number): Timing {
  const from = ref - span;
  const end = ref + 1;
  const res = resolveDurations(incidents, from, end);
  const dia = diagnoseDurations(incidents, from, end);
  const finite = Number.isFinite(span);
  const prevRes = finite ? resolveDurations(incidents, from - span, from) : [];
  const prevDia = finite ? diagnoseDurations(incidents, from - span, from) : [];
  return {
    mttrMs: mean(res),
    prevMttrMs: finite ? mean(prevRes) : null,
    resolvedN: res.length,
    prevResolvedN: prevRes.length,
    mttdMs: mean(dia),
    prevMttdMs: finite ? mean(prevDia) : null,
    diagnosedN: dia.length,
    prevDiagnosedN: prevDia.length,
  };
}

export interface AiQuality {
  /** Số incident mở trong kỳ đã có kết luận confidence. */
  diagnosed: number;
  /** Số incident mở trong kỳ (có hoặc chưa có kết luận), để thẻ ghi rõ "đã có kết luận / tổng" (G7-04). */
  opened: number;
  mix: Record<Confidence, number>;
  /** Tỉ lệ Uncertain (0–1); null khi chưa có chẩn đoán nào. */
  uncertainRate: number | null;
}

export function computeAiQuality(incidents: Incident[], ref: number, span: number): AiQuality {
  const from = ref - span;
  const mix: Record<Confidence, number> = { high: 0, medium: 0, uncertain: 0 };
  let opened = 0;
  for (const i of incidents) {
    const t = ts(i.opened_at);
    if (!(t >= from && t <= ref)) continue;
    opened += 1;
    if (i.confidence) mix[i.confidence] += 1;
  }
  const diagnosed = mix.high + mix.medium + mix.uncertain;
  return { diagnosed, opened, mix, uncertainRate: diagnosed ? mix.uncertain / diagnosed : null };
}

/** Hạn duyệt gần nhất của các đề xuất đang chờ duyệt trong một incident (từ GET /incidents/{id}). */
export function pendingDeadline(detail: IncidentDetail | undefined): { expiresAt: number | null; count: number } {
  const pending = (detail?.proposals ?? []).filter((p) => p.status === "pending");
  const t = pending.map((p) => ts(p.expires_at)).filter(Number.isFinite);
  return { expiresAt: t.length ? Math.min(...t) : null, count: pending.length };
}

export interface ReviewQueueItem {
  inc: IncidentListItem;
  /** Từ lúc nào bắt đầu chờ review: lần lưu / mở lại gần nhất (timeline), không có thì lúc incident kết thúc. */
  since: number | null;
}

/**
 * G6-10: post-mortem chờ Team Lead review (`review_status` = in_review, từ GET /incidents), chờ lâu nhất trước.
 * Cùng cách với `pendingDeadline`: chỉ đọc dữ liệu đã có, thiếu mốc thì null (xếp cuối), không đoán.
 */
export function reviewQueue(incidents: IncidentListItem[]): { items: ReviewQueueItem[]; count: number } {
  const items = incidents
    .filter((i) => i.review_status === "in_review")
    .map((inc) => {
      const t = inc.timeline
        .filter((e) => e.kind === "postmortem_saved" || e.kind === "review_reopened")
        .map((e) => ts(e.at))
        .filter(Number.isFinite);
      const fallback = ts(inc.resolved_at);
      return { inc, since: t.length ? Math.max(...t) : Number.isFinite(fallback) ? fallback : null };
    })
    .sort((a, b) => (a.since ?? Infinity) - (b.since ?? Infinity));
  return { items, count: items.length };
}

/** Đề xuất SRE còn gửi duyệt được: nháp / hết hạn, trên incident chưa xử lý xong. */
export function submittableProposals(detail: IncidentDetail | undefined): Proposal[] {
  if (!detail || detail.status === "resolved") return [];
  return detail.proposals.filter((p) => p.status === "draft" || p.status === "expired");
}

/** "1 giờ 24 phút", "3 phút", "45 giây"; null → "—". */
export function formatDuration(ms: number | null): string {
  if (ms === null || !Number.isFinite(ms)) return "—";
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s} giây`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} phút`;
  const h = Math.floor(m / 60);
  const mm = m % 60;
  if (h < 24) return mm ? `${h} giờ ${mm} phút` : `${h} giờ`;
  const d = Math.floor(h / 24);
  const hh = h % 24;
  return hh ? `${d} ngày ${hh} giờ` : `${d} ngày`;
}
