// Chọn đề xuất để hiển thị / hành động trên màn chi tiết (thuần, không UI — có unit test).
import { isActiveProposal } from "@/components/incident-display";
import type { IncidentDetail, Proposal } from "@/lib/types";

/** Đề xuất hiển thị chính: đề xuất đang hoạt động (nháp / chờ duyệt / đang chạy), không có thì cái mới nhất. */
export function mainProposal(incident: IncidentDetail): Proposal | null {
  return incident.proposals.find(isActiveProposal) ?? incident.proposals[0] ?? null;
}

const timeOr = (iso: string | null | undefined, fallback: number) => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? fallback : t;
};

/**
 * Đề xuất hiển thị thành khối riêng (spec F3 "Multiple pending"): MỌI đề xuất đang chờ duyệt, gần hết hạn trước — một
 * incident có thể có nhiều đề xuất pending cùng lúc (probe 2). Không có pending → đề xuất chính (mainProposal).
 */
export function primaryProposals(incident: IncidentDetail): Proposal[] {
  const pending = incident.proposals
    .filter((p) => p.status === "pending")
    .sort((a, b) => timeOr(a.expires_at, Infinity) - timeOr(b.expires_at, Infinity));
  if (pending.length) return pending;
  const main = mainProposal(incident);
  return main ? [main] : [];
}
