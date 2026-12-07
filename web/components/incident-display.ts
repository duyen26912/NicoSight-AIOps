// Nguồn nhãn + màu DUY NHẤT cho enum của backend (spec F5): Severity, IncidentStatus, ProposalStatus, Confidence.
// Nhãn hiển thị tiếng Việt lấy từ lib/i18n.ts (G4-15); khoá map vẫn đúng giá trị enum backend (src/models).
// Màu theo token semantic (app/globals.css): đỏ = critical / thất bại · cam = error · vàng = warning / chờ xử lý ·
// xanh lá = thành công · đen / xám đậm = thông tin. Hình dạng / icon đi kèm nằm ở components/incident-badges.tsx.
// Dùng chung cho Dashboard, danh sách và chi tiết incident.
import type {
  Confidence,
  EvidenceSource,
  FaultType,
  Incident,
  IncidentStatus,
  NoActionReason,
  Proposal,
  ProposalAction,
  ProposalStatus,
  RCAResult,
  ReviewStatus,
  Severity,
  UncertainReason,
} from "@/lib/types";
import {
  ACTION_VI,
  CONFIDENCE_VI,
  EVIDENCE_SOURCE_VI,
  INCIDENT_STATUS_VI,
  MONTH_SHORT_VI,
  PROPOSAL_STATUS_VI,
  REVIEW_STATUS_VI,
  SEVERITY_SEV,
  SEVERITY_VI,
} from "@/lib/i18n";

/** `IncidentStatus` hiển thị đúng giá trị backend (không suy diễn lại từ timeline; spec F5 v2). */
export const STATUS_LABEL: Record<IncidentStatus, string> = INCIDENT_STATUS_VI;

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
  uncertain: TONE.neutral, // = Confidence Uncertain: xám, icon circle-help (cùng một kiểu ở mọi nơi)
  awaiting_approval: TONE.warning,
  executing: TONE.progress,
  resolved: TONE.success,
  rejected: TONE.neutral,
  expired: TONE.neutral,
  failed: TONE.critical,
};

/** G6-9: review post-mortem sau sự cố (trục riêng với trạng thái incident; `not_ended` không hiện badge). */
export const REVIEW_STATUS_LABEL: Record<ReviewStatus, string> = REVIEW_STATUS_VI;

export const REVIEW_STATUS_CLASS: Record<ReviewStatus, string> = {
  not_ended: TONE.neutral,
  pending: TONE.neutral,
  not_required: TONE.neutral,
  in_review: TONE.info,
  changes_requested: TONE.warning,
  closed: TONE.success,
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

/**
 * Mức độ của incident = mức cao nhất trong các alert đã gom (backend tính). Đúng 4 giá trị `Severity` của backend;
 * không dùng P1–P4 hay "High / Medium" (spec D6). `error` dùng token `--high` có sẵn (không đổi tên token).
 * G5-36: nhãn ngắn là mã SEV (critical SEV0 … info SEV3); `SEVERITY_FULL` ("SEV0 · Nghiêm trọng") cho tooltip, bộ lọc.
 */
export const SEVERITY_LABEL: Record<Severity, string> = SEVERITY_SEV;
export const SEVERITY_NAME: Record<Severity, string> = SEVERITY_VI;
export const SEVERITY_FULL: Record<Severity, string> = {
  critical: `${SEVERITY_SEV.critical} · ${SEVERITY_VI.critical}`,
  error: `${SEVERITY_SEV.error} · ${SEVERITY_VI.error}`,
  warning: `${SEVERITY_SEV.warning} · ${SEVERITY_VI.warning}`,
  info: `${SEVERITY_SEV.info} · ${SEVERITY_VI.info}`,
};

/** Badge đặc (solid): danh sách incident, header chi tiết. */
export const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-critical text-critical-foreground",
  error: "bg-high text-high-foreground",
  warning: "bg-warning text-warning-foreground",
  info: "bg-info/10 text-info",
};

/** Badge nhạt (soft): chỗ dày đặc như Tổng quan. */
export const SEVERITY_SOFT_CLASS: Record<Severity, string> = {
  critical: "bg-critical/10 text-critical",
  error: "bg-high/10 text-high",
  warning: "bg-warning/10 text-warning",
  info: "bg-info/10 text-info",
};

/** Chỉ màu chữ: nhãn severity nằm trong một dòng chữ (vd. dòng hoạt động gần đây). */
export const SEVERITY_TEXT_CLASS: Record<Severity, string> = {
  critical: "text-critical",
  error: "text-high",
  warning: "text-warning",
  info: "text-info",
};

/** Màu confidence: High xanh lá · Medium cam (token --high) · Uncertain xám. */
export const CONFIDENCE_CLASS: Record<Confidence, string> = {
  high: TONE.success,
  medium: "border-high/30 bg-high/10 text-high",
  uncertain: TONE.neutral,
};

/**
 * `Confidence` do code backend tính (Verifier / consensus), không từ LLM. Nhãn không kèm "3/3": số lần chạy
 * thực tế nằm ở `rca.runs` (mặc định 1), nên tỉ lệ cố định dễ hiểu sai.
 */
export const CONFIDENCE_LABEL: Record<Confidence, string> = CONFIDENCE_VI;

/** Nghĩa tiếng Việt, ghép sau nhãn gốc ở thẻ "Độ tin cậy": "Medium (Trung bình)". Badge vẫn dùng CONFIDENCE_LABEL. */
export const CONFIDENCE_LABEL_VI: Record<Confidence, string> = CONFIDENCE_VI;

/** Trước đây ghép nhãn Anh + nghĩa Việt; giao diện đã Việt hoá nên chỉ còn nhãn tiếng Việt. */
export function confidenceWithGloss(c: Confidence): string {
  return CONFIDENCE_LABEL[c];
}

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

/** Nguồn alert (`Alert.source`). */
export const ALERT_SOURCE_LABEL: Record<string, string> = {
  alertmanager: "Alertmanager",
  pagerduty: "PagerDuty",
  anomaly: "Detector bất thường",
};

/** G5-20: kết luận chắc nhưng không có thao tác an toàn (rca.no_action). Status vẫn `uncertain` (phương án A). */
export const NEEDS_HUMAN_LABEL = "Cần người xử lý";
export const NEEDS_HUMAN_CLASS = TONE.info; // thông tin (chữ đậm đen), khác xám nhạt / cảnh báo của "Không chắc"

export const NO_ACTION_REASON_LABEL: Record<NoActionReason, string> = {
  no_safe_action: "Không có thao tác nào trong danh sách cho phép phù hợp",
  network_path: "Lỗi nằm trên đường mạng, restart / scale không sửa được",
  external_dependency: "Nguyên nhân nằm ở dịch vụ hoặc hạ tầng bên ngoài",
  protected_target: "Đối tượng nằm trong danh sách được bảo vệ, không tự thao tác",
  policy_blocked: "Chính sách an toàn chặn thao tác",
  rejected_before: "Thao tác tương tự đã bị từ chối trước đó",
};

/**
 * Incident `uncertain` nhưng đã xác định nguyên nhân (có `rca.no_action`) → hiện "Cần người xử lý", không phải "Không chắc".
 * Danh sách / thông báo không có `rca`: RCA uncertain luôn có confidence = uncertain, nên status uncertain mà confidence
 * high / medium chỉ có thể là no_action.
 */
export function needsHumanAction(inc: Pick<Incident, "status" | "confidence"> & { rca?: Pick<RCAResult, "no_action"> | null }): boolean {
  if (inc.status !== "uncertain") return false;
  if (inc.rca) return !!inc.rca.no_action;
  return inc.confidence === "high" || inc.confidence === "medium";
}

/** Câu thay "Chưa có đề xuất" ở panel đề xuất khi RCA đã có kết quả. */
export function emptyProposalMessage(
  rca: Pick<RCAResult, "confidence" | "no_action"> & Partial<Pick<RCAResult, "uncertain_reason">> | null | undefined,
): string {
  if (!rca) return "Chưa có đề xuất. Agent sẽ tạo bản nháp sau khi chẩn đoán xong (MVP-04), hoặc SRE tự tạo.";
  if (rca.no_action) {
    return `Agent không đề xuất thao tác: ${NO_ACTION_REASON_LABEL[rca.no_action.reason]}. SRE có thể tự tạo đề xuất nếu thấy phù hợp.`;
  }
  if (rca.confidence === "uncertain") {
    // G6-17: nêu lý do Không chắc thay vì câu chung.
    const why = rca.uncertain_reason ? ` (${UNCERTAIN_REASON_LABEL[rca.uncertain_reason]})` : "";
    return `AI không chắc${why} nên không có đề xuất tự động. SRE có thể tự tạo đề xuất.`;
  }
  return "Chưa có đề xuất cho incident này.";
}

export const EVIDENCE_SOURCE_LABEL: Record<EvidenceSource, string> = EVIDENCE_SOURCE_VI;

export const PROPOSAL_STATUS_LABEL: Record<ProposalStatus, string> = PROPOSAL_STATUS_VI;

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

export const ACTION_LABEL: Record<ProposalAction, string> = ACTION_VI;

/** Câu lệnh đọc được cho người duyệt, vd. "rollout restart deployment/paymentservice". */
export function describeAction(
  p: Pick<Proposal, "action" | "target" | "replicas"> & Pick<Partial<Proposal>, "pod" | "revision">,
): string {
  if (p.action === "delete_pod") return `delete pod/${p.pod ?? "?"} (deployment/${p.target})`;
  if (p.action === "rollout_undo") {
    return `rollout undo deployment/${p.target}` + (p.revision != null ? ` --to-revision=${p.revision}` : "");
  }
  const base = `${ACTION_LABEL[p.action]} deployment/${p.target}`;
  return p.action === "scale" ? `${base} --replicas=${p.replicas ?? "?"}` : base;
}

/**
 * Lệnh kubectl tương đương để hiện trong khung lệnh (copy được, chạy tay khi cần), vd.
 * "kubectl -n boutique rollout restart deployment/paymentservice". Executor của backend gọi API Kubernetes bằng
 * ServiceAccount riêng, không chạy lệnh này. null khi chưa đủ thông tin (delete pod chưa chốt pod).
 */
export function kubectlCommand(
  p: Pick<Proposal, "action" | "target" | "replicas"> & Pick<Partial<Proposal>, "pod" | "revision" | "namespace">,
): string | null {
  const ns = `kubectl -n ${p.namespace || "boutique"}`;
  switch (p.action) {
    case "rollout_restart":
      return `${ns} rollout restart deployment/${p.target}`;
    case "scale":
      return p.replicas != null ? `${ns} scale deployment/${p.target} --replicas=${p.replicas}` : null;
    case "delete_pod":
      return p.pod ? `${ns} delete pod/${p.pod}` : null;
    case "rollout_undo":
      return `${ns} rollout undo deployment/${p.target}${p.revision != null ? ` --to-revision=${p.revision}` : ""}`;
  }
}

/** Thao tác viết bằng lời thường, vd. "Khởi động lại paymentservice". Lệnh kỹ thuật: `describeAction`. */
export function actionSentence(p: Pick<Proposal, "action" | "target" | "replicas" | "previous_replicas"> & Partial<Pick<Proposal, "pod" | "revision">>): string {
  switch (p.action) {
    case "rollout_restart":
      return `Khởi động lại ${p.target}`;
    case "scale":
      return p.previous_replicas != null && p.replicas != null
        ? `Đổi ${p.target} từ ${p.previous_replicas} lên ${p.replicas} replica`
        : `Đổi ${p.target} thành ${p.replicas ?? "?"} replica`;
    case "delete_pod":
      return `Xoá pod ${p.pod ?? "lỗi"} của ${p.target} để tạo lại`;
    case "rollout_undo":
      return `Quay ${p.target} về bản trước${p.revision != null ? ` (revision ${p.revision})` : ""}`;
  }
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

/** "UTC+07:00" của múi giờ trình duyệt tại thời điểm `d`. */
export function utcOffsetLabel(d: Date): string {
  const off = -d.getTimezoneOffset();
  const sign = off < 0 ? "-" : "+";
  const a = Math.abs(off);
  return `UTC${sign}${pad(Math.floor(a / 60))}:${pad(a % 60)}`;
}

/**
 * Tooltip cho giờ hiển thị bởi `formatDateTime` (G6-17): giờ trên trang là giờ trình duyệt, còn text bằng chứng / log
 * / Prometheus thường ghi UTC → ghi rõ cả hai và năm. Không đổi định dạng của `formatDateTime`.
 */
export function dateTimeTitle(iso: string | null | undefined): string | undefined {
  if (!iso) return undefined;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return undefined;
  const utc = `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())} UTC`;
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${formatClock(d)} giờ trình duyệt (${utcOffsetLabel(d)}) · ${utc}`;
}


/** "20 Th11, 09:30" giờ địa phương, không có giây — dòng mô tả header chi tiết incident. */
export function formatShortDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getDate()} ${MONTH_SHORT_VI[d.getMonth()]}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "1 alert" / "3 alert". */
export function alertCountLabel(n: number): string {
  return `${n} alert`;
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
