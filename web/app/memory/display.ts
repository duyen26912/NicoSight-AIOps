// Nhãn + bộ lọc của trang Memory (G4-15). Lọc ở client trên toàn bộ lý do reject đã tải (kho nhỏ, giống Audit).
import { MEMORY_VI } from "@/lib/i18n";
import type { KnowledgeSource, PostMortemMemoryItem, RejectionMemoryItem, RejectionStatus, TrainBucket } from "@/lib/types";

export const MEMORY_TABS = ["postmortems", "rejections", "runbooks", "train"] as const;
export type MemoryTab = (typeof MEMORY_TABS)[number];

export function memoryTab(value: string | null): MemoryTab {
  return MEMORY_TABS.find((tab) => tab === value) ?? "postmortems";
}

export function filterPostMortems(items: PostMortemMemoryItem[], service: string, fault: string, showUnused: boolean) {
  return items.filter((pm) => (showUnused || pm.in_memory) && (!service || pm.service === service) && (!fault || pm.fault_type === fault));
}

export const SOURCE_LABEL: Record<KnowledgeSource, string> = {
  runbook: "Runbook",
  train_incident: "Sự cố Train",
  rejection: MEMORY_VI.rejections,
  postmortem: MEMORY_VI.postmortems,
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

// ---------- Sự cố Train: số thẻ theo bộ × loại lỗi (train_breakdown, G4-14) ----------

const SYSTEM_LABEL: Record<string, string> = { ob: "Online Boutique", ss: "Sock Shop", tt: "Train Ticket" };

/** "re1-ob" → "RE1-OB (Online Boutique)"; giá trị lạ (vd. "unknown") giữ nguyên. */
export function datasetLabel(dataset: string): string {
  const m = /^(re\d+)-(\w+)$/i.exec(dataset);
  if (!m) return dataset === "unknown" ? "Không rõ bộ" : dataset;
  const system = SYSTEM_LABEL[m[2].toLowerCase()];
  return `${dataset.toUpperCase()}${system ? ` (${system})` : ""}`;
}

export interface TrainMatrix {
  datasets: string[];
  faults: string[];
  /** count[dataset][fault]; ô không có thẻ = 0. */
  count: Record<string, Record<string, number>>;
  rowTotal: Record<string, number>;
  rowVector: Record<string, number>;
  colTotal: Record<string, number>;
  total: number;
  withVector: number;
}

/** Bảng chéo bộ × loại lỗi; thứ tự bộ / loại lỗi theo bảng chữ cái (backend đã sắp như vậy). */
export function trainMatrix(buckets: TrainBucket[]): TrainMatrix {
  const datasets = [...new Set(buckets.map((b) => b.dataset))].sort();
  const faults = [...new Set(buckets.map((b) => b.fault))].sort();
  const count: TrainMatrix["count"] = Object.fromEntries(datasets.map((d) => [d, Object.fromEntries(faults.map((f) => [f, 0]))]));
  const rowTotal: Record<string, number> = Object.fromEntries(datasets.map((d) => [d, 0]));
  const rowVector: Record<string, number> = Object.fromEntries(datasets.map((d) => [d, 0]));
  const colTotal: Record<string, number> = Object.fromEntries(faults.map((f) => [f, 0]));
  let total = 0;
  let withVector = 0;
  for (const b of buckets) {
    count[b.dataset][b.fault] += b.count;
    rowTotal[b.dataset] += b.count;
    rowVector[b.dataset] += b.with_vector;
    colTotal[b.fault] += b.count;
    total += b.count;
    withVector += b.with_vector;
  }
  return { datasets, faults, count, rowTotal, rowVector, colTotal, total, withVector };
}
