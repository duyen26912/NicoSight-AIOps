// Nhãn tiếng Việt + màu cho màn chi tiết incident (MVP-12), theo "Quy ước giao diện" (docs/g1/03_wireframe_ui_flow.md §3):
// đỏ = critical / thất bại · cam = high · vàng = medium / chờ xử lý · xanh lá = thành công · xanh dương = thông tin.
// Để riêng trong route này để MVP-12 không sửa file dùng chung của nhánh khác; gộp với lib/ khi các nhánh đã vào develop.
import type {
  Confidence,
  EvidenceSource,
  FaultType,
  Incident,
  IncidentStatus,
  Proposal,
  ProposalAction,
  ProposalStatus,
  Severity,
  UncertainReason,
} from "@/lib/types";

export const STATUS_LABEL: Record<IncidentStatus, string> = {
  new: "Mới",
  diagnosing: "Đang chẩn đoán",
  uncertain: "Không chắc",
  awaiting_approval: "Chờ duyệt",
  executing: "Đang thực thi",
  resolved: "Đã xử lý",
  rejected: "Bị từ chối",
  expired: "Hết hạn",
  failed: "Thất bại",
};

export const STATUS_CLASS: Record<IncidentStatus, string> = {
  new: "border-sky-300 bg-sky-50 text-sky-800 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200",
  diagnosing: "border-sky-300 bg-sky-50 text-sky-800 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200",
  uncertain: "border-dashed border-amber-400 text-amber-800 dark:border-amber-600 dark:text-amber-200",
  awaiting_approval:
    "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200",
  executing: "border-violet-300 bg-violet-50 text-violet-800 dark:border-violet-800 dark:bg-violet-950 dark:text-violet-200",
  resolved:
    "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  rejected: "border-border bg-muted text-muted-foreground",
  expired: "border-border bg-muted text-muted-foreground",
  failed: "border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200",
};

/** Mức độ của incident = mức cao nhất trong các alert đã gom (backend tính). */
export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical",
  error: "High",
  warning: "Medium",
  info: "Info",
};

export const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-red-600 text-white dark:bg-red-500",
  error: "bg-orange-500 text-white dark:bg-orange-500",
  warning: "bg-amber-300 text-amber-950 dark:bg-amber-400",
  info: "bg-sky-100 text-sky-900 dark:bg-sky-900 dark:text-sky-100",
};

/** Confidence theo luật 3 lần chạy: 3/3 khớp = Cao · 2/3 = Trung bình · còn lại = Không chắc. */
export const CONFIDENCE_LABEL: Record<Confidence, string> = {
  high: "Cao (3/3)",
  medium: "Trung bình (2/3)",
  uncertain: "Không chắc",
};

export const FAULT_TYPE_LABEL: Record<FaultType, string> = {
  cpu: "cpu (CPU cao)",
  mem: "mem (rò rỉ / thiếu bộ nhớ)",
  disk: "disk (đầy / chậm đĩa)",
  delay: "delay (độ trễ mạng)",
  loss: "loss (mất gói)",
  socket: "socket (cạn kết nối)",
  pod_failure: "pod_failure (pod hỏng)",
  code: "code (lỗi mã nguồn)",
};

/** Lý do agent trả Không chắc (khung Uncertain). */
export const UNCERTAIN_REASON_LABEL: Record<UncertainReason, string> = {
  insufficient_sources: "Không đủ bằng chứng từ ≥ 2 nguồn (metrics / logs / traces)",
  path_invalid: "Đường lan truyền không khớp topology",
  no_consensus: "3 lần chạy không cùng kết luận (top-1 khớp < 2/3)",
  budget_exceeded: "Vượt ngân sách chi phí / số bước của agent",
  timeout: "Chẩn đoán quá thời gian cho phép",
  no_suspects: "Không có service nào bất thường đủ để nghi",
  error: "Agent gặp lỗi khi chẩn đoán",
  not_implemented: "Chẩn đoán chưa được bật",
};

export const EVIDENCE_SOURCE_LABEL: Record<EvidenceSource, string> = {
  metrics: "Metrics",
  logs: "Logs",
  traces: "Traces",
  topology: "Topology",
};

export const PROPOSAL_STATUS_LABEL: Record<ProposalStatus, string> = {
  draft: "Nháp — chờ SRE gửi duyệt",
  pending: "Chờ Team Lead duyệt",
  executing: "Đang thực thi",
  executed: "Đã thực thi",
  rejected: "Bị từ chối",
  expired: "Hết hạn",
  rolled_back: "Thất bại — đã rollback",
  escalated: "Thất bại — đã escalate",
};

export const PROPOSAL_STATUS_CLASS: Record<ProposalStatus, string> = {
  draft: "border-border bg-muted text-foreground",
  pending: STATUS_CLASS.awaiting_approval,
  executing: STATUS_CLASS.executing,
  executed: STATUS_CLASS.resolved,
  rejected: STATUS_CLASS.rejected,
  expired: STATUS_CLASS.expired,
  rolled_back: STATUS_CLASS.failed,
  escalated: STATUS_CLASS.failed,
};

export const ACTION_LABEL: Record<ProposalAction, string> = {
  rollout_restart: "rollout restart",
  scale: "scale",
};

/** Câu lệnh đọc được cho người duyệt, vd. "rollout restart deployment/paymentservice". */
export function describeAction(p: Pick<Proposal, "action" | "target" | "replicas">): string {
  const base = `${ACTION_LABEL[p.action]} deployment/${p.target}`;
  return p.action === "scale" ? `${base} --replicas=${p.replicas ?? "?"}` : base;
}

/** Đề xuất còn "sống" (chưa có kết cục) — mỗi incident chỉ nên có một. */
export function isActiveProposal(p: Proposal): boolean {
  return p.status === "draft" || p.status === "pending" || p.status === "executing";
}

/** Mô tả ngắn từ sự kiện mở incident, vd. "ServiceLatencyHigh (frontend)". */
export function incidentSummary(incident: Incident): string | null {
  const opened = incident.timeline.find((e) => e.kind === "incident_opened");
  if (!opened) return null;
  return opened.message.replace(/^Mở incident từ [^:]+:\s*/, "") || null;
}

const pad = (n: number) => n.toString().padStart(2, "0");

export function formatClock(d: Date): string {
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/** "dd/mm hh:mm:ss" giờ địa phương. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${formatClock(d)}`;
}

/** Đếm ngược "mm:ss" (hoặc "h:mm:ss" khi ≥ 1 giờ) tới `iso`; null nếu đã qua hoặc không có. */
export function countdown(iso: string | null | undefined, nowMs: number): string | null {
  if (!iso) return null;
  const left = Math.ceil((Date.parse(iso) - nowMs) / 1000);
  if (!Number.isFinite(left) || left <= 0) return null;
  const h = Math.floor(left / 3600);
  const mmss = `${pad(Math.floor((left % 3600) / 60))}:${pad(left % 60)}`;
  return h > 0 ? `${h}:${mmss}` : mmss;
}
