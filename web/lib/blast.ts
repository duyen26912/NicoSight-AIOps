// Hiển thị blast radius của đề xuất (G5-35). Chỉ định dạng: mọi con số và cơ sở tính do backend tính
// (src/hitl/blast_radius.py); thiếu số thì nói thiếu, không tự đoán.
import type { BlastRadius, Disruption } from "./types";

export const DISRUPTION_LABEL: Record<Disruption, string> = {
  none: "Không rớt request",
  brief: "Có thể rớt request chốc lát",
  unknown: "Chưa rõ có rớt request",
};

export function servicesText(b: BlastRadius): string {
  return b.services.length ? b.services.join(", ") : "Không service nào khác";
}

export function podsText(b: BlastRadius): string {
  if (b.pods == null) return "? pod";
  return b.pods_after != null ? `${b.pods} → ${b.pods_after} pod` : `${b.pods} pod`;
}

export function durationText(seconds: number): string {
  if (seconds < 90) return `~${seconds} s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s ? `~${m} phút ${s} s` : `~${m} phút`;
}

/** "~40 s (median 3 lần …)" hoặc "Chưa ước lượng được thời gian (…)". */
export function estimateText(b: BlastRadius): string {
  const basis = b.estimate_basis ? ` (${b.estimate_basis})` : "";
  return b.estimate_seconds != null ? `${durationText(b.estimate_seconds)}${basis}` : `Chưa ước lượng được thời gian${basis}`;
}

/** Một dòng cho card: "checkoutservice, frontend · 1 pod · không rớt request · ~40 s". */
export function blastSummary(b: BlastRadius): string {
  const parts = [servicesText(b), podsText(b), (DISRUPTION_LABEL[b.disruption] ?? DISRUPTION_LABEL.unknown).toLowerCase()];
  if (b.estimate_seconds != null) parts.push(durationText(b.estimate_seconds));
  return parts.join(" · ");
}
