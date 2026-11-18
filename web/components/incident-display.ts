// Nhãn tiếng Việt + màu cho màn chi tiết incident (MVP-12), theo "Quy ước giao diện" (docs/g1/03_wireframe_ui_flow.md §3):
// đỏ = critical / thất bại · cam = high · vàng = medium / chờ xử lý · xanh lá = thành công · xanh dương = thông tin.
// Dùng chung cho Dashboard, danh sách và chi tiết incident (chuyển từ app/incidents/[id]/display.ts).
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

// Màu lấy từ token semantic trong app/globals.css (info / warning / progress / success / critical) — không hardcode palette.
const TONE = {
  info: "border-info/30 bg-info/10 text-info",
  warning: "border-warning/30 bg-warning/10 text-warning",
  progress: "border-progress/30 bg-progress/10 text-progress",
  success: "border-success/30 bg-success/10 text-success",
  critical: "border-critical/30 bg-critical/10 text-critical",
  neutral: "border-border bg-muted text-muted-foreground",
} as const;

export const STATUS_CLASS: Record<IncidentStatus, string> = {
  new: TONE.info,
  diagnosing: TONE.info,
  uncertain: "border-dashed border-warning/60 bg-transparent text-warning",
  awaiting_approval: TONE.warning,
  executing: TONE.progress,
  resolved: TONE.success,
  rejected: TONE.neutral,
  expired: TONE.neutral,
  failed: TONE.critical,
};

/** Trạng thái kết thúc: incident không còn "đang mở" (dùng chung Tổng quan + danh sách để số liệu khớp nhau). */
const CLOSED_STATUSES: readonly IncidentStatus[] = ["resolved", "rejected", "expired", "failed"];

export function isOpenIncident(inc: Pick<Incident, "status">): boolean {
  return !CLOSED_STATUSES.includes(inc.status);
}

/** Service bị ảnh hưởng của các incident: gồm cả root cause (có thể không phát alert), khớp bộ lọc Service. */
export function affectedServices(incidents: Pick<Incident, "root_cause" | "services">[]): string[] {
  return [...new Set(incidents.flatMap((i) => (i.root_cause ? [i.root_cause, ...i.services] : i.services)))];
}

/** Mức độ của incident = mức cao nhất trong các alert đã gom (backend tính). */
export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical",
  error: "High",
  warning: "Medium",
  info: "Info",
};

/** Mức ưu tiên xử lý suy từ severity (P1 = khẩn nhất). */
export const PRIORITY_LABEL: Record<Severity, string> = { critical: "P1", error: "P2", warning: "P3", info: "P4" };

export const PRIORITY_CLASS: Record<Severity, string> = {
  critical: "bg-critical/10 text-critical",
  error: "bg-high/10 text-high",
  warning: "bg-warning/10 text-warning",
  info: "bg-info/10 text-info",
};

export const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-critical text-critical-foreground",
  error: "bg-high text-high-foreground",
  warning: "bg-warning text-warning-foreground",
  info: "bg-info/10 text-info",
};

/** Màu confidence: xanh lá = chắc chắn · vàng = trung bình · viền đứt = không chắc. */
export const CONFIDENCE_CLASS: Record<Confidence, string> = {
  high: TONE.success,
  medium: TONE.warning,
  uncertain: "border-dashed border-warning/60 bg-transparent text-warning",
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

/** "vừa xong", "5 phút trước", "3 giờ trước", "2 ngày trước"; thời điểm tương lai (lệch đồng hồ) coi như vừa xong. */
export function relativeTime(iso: string | null | undefined, nowMs: number): string {
  if (!iso) return "—";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return iso;
  const s = Math.max(0, Math.round((nowMs - t) / 1000));
  if (s < 60) return "vừa xong";
  if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
  if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
  return `${Math.floor(s / 86400)} ngày trước`;
}
