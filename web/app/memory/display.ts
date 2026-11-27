// Nhãn + bộ lọc của trang Memory (G4-15). Lọc ở client trên toàn bộ lý do reject đã tải (kho nhỏ, giống Audit).
import type { KnowledgeSource, RejectionMemoryItem, RejectionStatus } from "@/lib/types";

export const SOURCE_LABEL: Record<KnowledgeSource, string> = {
  runbook: "Runbook",
  train_incident: "Sự cố Train",
  rejection: "Lý do bị từ chối",
};

export const SOURCE_ORDER: KnowledgeSource[] = ["rejection", "runbook", "train_incident"];

export const REJECTION_STATUS_LABEL: Record<RejectionStatus, string> = {
  active: "Còn hiệu lực",
  retracted: "Đã thu hồi",
};

export const REJECTION_STATUS_ORDER: RejectionStatus[] = ["active", "retracted"];

export interface RejectionFilters {
  service: string | null;
  action: string | null;
  status: RejectionStatus | null;
  q: string;
}

export const EMPTY_FILTERS: RejectionFilters = { service: null, action: null, status: null, q: "" };

export function hasActiveFilters(f: RejectionFilters): boolean {
  return f.service !== null || f.action !== null || f.status !== null || f.q.trim() !== "";
}

/** Service để lọc: giống backend (`service` khớp service đã kết luận hoặc target). */
export function servicesOf(r: RejectionMemoryItem): string[] {
  return [...new Set([r.service, r.target].filter((s): s is string => !!s))];
}

export function applyRejectionFilters(items: RejectionMemoryItem[], f: RejectionFilters): RejectionMemoryItem[] {
  const q = f.q.trim().toLowerCase();
  return items.filter((r) => {
    if (f.status && r.status !== f.status) return false;
    if (f.action && r.action !== f.action) return false;
    if (f.service && !servicesOf(r).includes(f.service)) return false;
    if (q) {
      const hay = [r.id, r.reason, r.service, r.target, r.root_cause, r.incident_id, r.proposal_id, r.rejected_by, r.action]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function distinctServices(items: RejectionMemoryItem[]): string[] {
  return [...new Set(items.flatMap(servicesOf))].sort();
}

export function distinctActions(items: RejectionMemoryItem[]): string[] {
  return [...new Set(items.map((r) => r.action).filter((a): a is string => !!a))].sort();
}
