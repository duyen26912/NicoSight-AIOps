// Dữ liệu trang Phê duyệt (G5-41): phần thuần, có unit test. Chỉ dùng trường API có thật.
// Đề xuất lấy từ GET /proposals, incident từ GET /incidents (approvals-api.ts).
import { fold } from "@/components/command-search";
import type { BlastRadius, Incident, Proposal, ProposalStatus, Severity } from "@/lib/types";

// ---------- tab và trạng thái ----------

export const TABS = ["pending", "approved", "rejected"] as const;
export type ApprovalTab = (typeof TABS)[number];

export const TAB_LABEL: Record<ApprovalTab, string> = {
  pending: "Chờ phê duyệt",
  approved: "Đã phê duyệt",
  rejected: "Đã từ chối",
};

/** Trạng thái backend hiện ở trang này. `draft` chưa gửi, `expired` chưa ai quyết định: không thuộc tab nào. */
export const LISTED_STATUSES = ["pending", "executing", "executed", "rolled_back", "escalated", "rejected"] as const;
export type ListedStatus = (typeof LISTED_STATUSES)[number];

export function tabOf(status: ProposalStatus): ApprovalTab | null {
  switch (status) {
    case "pending":
      return "pending";
    case "executing":
    case "executed":
    case "rolled_back":
    case "escalated":
      return "approved";
    case "rejected":
      return "rejected";
    default:
      return null;
  }
}

// ---------- tác động ----------

export const IMPACTS = ["high", "medium", "low", "unknown"] as const;
export type Impact = (typeof IMPACTS)[number];

export const IMPACT_LABEL: Record<Impact, string> = {
  high: "Cao",
  medium: "Trung bình",
  low: "Thấp",
  unknown: "Chưa rõ",
};

/**
 * Backend không có trường "mức tác động"; suy ra từ blast radius (G5-35): không rớt request → Thấp; có thể rớt request
 * và không service nào gọi tới target → Trung bình; có thể rớt request và có service gọi tới → Cao.
 * Thiếu dữ liệu → "Chưa rõ", không đoán.
 */
export function impactOf(blast: BlastRadius | null | undefined): Impact {
  if (blast?.disruption === "none") return "low";
  if (blast?.disruption === "brief") return blast.services.length ? "high" : "medium";
  return "unknown";
}

// ---------- dòng bảng ----------

export interface ApprovalRow {
  proposal: Proposal;
  status: ListedStatus;
  tab: ApprovalTab;
  /** null khi incident của đề xuất không có trong GET /incidents. */
  incident: Incident | null;
  severity: Severity | null;
  impact: Impact;
  /** SRE đã gửi duyệt. */
  sender: string | null;
}

/** Ghép đề xuất với incident, gửi gần nhất lên đầu. */
export function approvalRows(proposals: readonly Proposal[], incidents: readonly Incident[]): ApprovalRow[] {
  const byId = new Map(incidents.map((i) => [i.id, i]));
  const sentAt = (p: Proposal) => Date.parse(p.submitted_at ?? p.created_at) || 0;
  return proposals
    .flatMap((proposal): ApprovalRow[] => {
      const tab = tabOf(proposal.status);
      if (!tab) return [];
      const incident = byId.get(proposal.incident_id) ?? null;
      return [
        {
          proposal,
          status: proposal.status as ListedStatus,
          tab,
          incident,
          severity: incident?.severity ?? null,
          impact: impactOf(proposal.blast_radius),
          sender: proposal.requester,
        },
      ];
    })
    .sort((a, b) => sentAt(b.proposal) - sentAt(a.proposal));
}

// ---------- bộ lọc ----------

/** Số đề xuất mỗi trang; xem thêm bằng nút trang sau. */
export const PAGE_SIZE = 10;

export interface ApprovalFilters {
  q: string;
  severity: Severity | null;
  impact: Impact | null;
  service: string | null;
  status: ListedStatus | null;
  sender: string | null;
}

export const EMPTY_FILTERS: ApprovalFilters = { q: "", severity: null, impact: null, service: null, status: null, sender: null };

export function hasActiveFilters(f: ApprovalFilters): boolean {
  return Boolean(f.q || f.severity || f.impact || f.service || f.status || f.sender);
}

/** Ô tìm kiếm: mã incident, service (đối tượng đề xuất + service bị ảnh hưởng). Không phân biệt hoa thường, dấu. */
function matchesQuery(row: ApprovalRow, q: string): boolean {
  const needle = fold(q.trim());
  if (!needle) return true;
  const fields = [row.proposal.incident_id, row.proposal.target, ...(row.incident?.services ?? [])];
  return fields.some((s) => fold(s).includes(needle));
}

export function applyFilters(rows: readonly ApprovalRow[], f: ApprovalFilters): ApprovalRow[] {
  return rows.filter(
    (r) =>
      matchesQuery(r, f.q) &&
      (!f.severity || r.severity === f.severity) &&
      (!f.impact || r.impact === f.impact) &&
      (!f.service || r.proposal.target === f.service) &&
      (!f.status || r.status === f.status) &&
      (!f.sender || r.sender === f.sender),
  );
}

export function countByTab(rows: readonly ApprovalRow[]): Record<ApprovalTab, number> {
  const out: Record<ApprovalTab, number> = { pending: 0, approved: 0, rejected: 0 };
  for (const r of rows) out[r.tab] += 1;
  return out;
}

export function serviceOptions(rows: readonly ApprovalRow[]): string[] {
  return [...new Set(rows.map((r) => r.proposal.target))].sort();
}

export function senderOptions(rows: readonly ApprovalRow[]): string[] {
  return [...new Set(rows.flatMap((r) => (r.sender ? [r.sender] : [])))].sort();
}
