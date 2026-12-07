// Logic thuần của tab Post-mortem và Hoạt động (G5-05): trạng thái "đã kết thúc", nhãn 4 phần, so sánh bản đang sửa,
// và dòng Hoạt động dựng từ audit của incident. Tách khỏi component để test không cần dựng giao diện.
import { actionLabel, reasonOf, roleLabel, summaryOf, type AuditOutcome } from "@/app/audit/display";
import type {
  AuditLog,
  AuditRecord,
  Incident,
  IncidentStatus,
  PostMortem,
  PostMortemMemory,
  PostMortemReview,
  PostMortemSections,
  ReviewAction,
  ReviewStatus,
  Role,
  Severity,
} from "@/lib/types";

/** Backend chỉ cho xem post-mortem khi incident đã kết thúc; còn lại 409 INCIDENT_NOT_ENDED (G5-03). */
const ENDED: ReadonlySet<IncidentStatus> = new Set(["resolved", "failed", "rejected", "expired"]);
export const isIncidentEnded = (status: IncidentStatus): boolean => ENDED.has(status);

export const SECTION_KEYS = ["timeline", "root_cause", "remediation", "outcome"] as const;
export const SECTION_LABEL: Record<(typeof SECTION_KEYS)[number], string> = {
  timeline: "Dòng thời gian",
  root_cause: "Nguyên nhân gốc",
  remediation: "Cách xử lý",
  outcome: "Kết quả",
};
/** Giới hạn mỗi phần của backend (src/models/postmortem.py). */
export const SECTION_MAX = 20_000;

export const sectionsEqual = (a: PostMortemSections, b: PostMortemSections): boolean =>
  SECTION_KEYS.every((k) => a[k] === b[k]);

/** Phần vượt giới hạn ký tự (nút Lưu bị khoá, tránh chờ 422 từ backend). */
export const overLimitKeys = (s: PostMortemSections) => SECTION_KEYS.filter((k) => s[k].length > SECTION_MAX);

export const POSTMORTEM_CONFLICT = "POSTMORTEM_CONFLICT";
export const INCIDENT_NOT_ENDED = "INCIDENT_NOT_ENDED";

const EMPTY_MEMORY: PostMortemMemory = { use: false, service: null, fault_type: null, remediation: "unknown" };
const SERVICE_PATTERN = /^[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?$/;

export function editableMemory(pm: PostMortem): PostMortemMemory {
  const memory = pm.memory ?? EMPTY_MEMORY;
  return { ...memory, use: pm.status === "saved" && memory.use };
}

export function memoryEqual(a: PostMortemMemory, b: PostMortemMemory): boolean {
  return a.use === b.use && a.service === b.service && a.fault_type === b.fault_type && a.remediation === b.remediation;
}

export function memoryServiceError(memory: PostMortemMemory): string | null {
  const service = memory.service?.trim();
  if (!service) return memory.use ? "Nhập service gốc để dùng post-mortem làm kinh nghiệm." : null;
  return SERVICE_PATTERN.test(service) ? null : "Nhập tên Deployment hợp lệ, tối đa 63 ký tự.";
}

// ---------- Review sau sự cố (G6-9) ----------
// Trục riêng với trạng thái incident (v2.39: incident không cần post-mortem → not_required, Lead đóng sớm / yêu cầu viết):
// pending → (SRE lưu) in_review → Team Lead đóng (closed, khoá sửa) hoặc trả lại có lý
// do (changes_requested, SRE lưu lại → in_review); Team Lead mở lại bản đã đóng (bắt buộc lý do). Backend là nơi kiểm
// luật thật (src/services/postmortem.py); ở đây chỉ để ẩn / khoá nút cho đúng và để mock mô phỏng.

export const POSTMORTEM_CLOSED = "POSTMORTEM_CLOSED";
export const REVIEW_CONFLICT = "REVIEW_CONFLICT";
/** Giới hạn lý do của backend (src/models/postmortem.py::MAX_REVIEW_REASON_CHARS). */
export const REVIEW_REASON_MAX = 2000;

export const REVIEW_ACTION_LABEL: Record<ReviewAction, string> = {
  close: "Duyệt & đóng",
  return: "Trả lại",
  reopen: "Mở lại",
  waive: "Đóng, không cần post-mortem",
  require: "Yêu cầu post-mortem",
};

// ---------- Có cần post-mortem không (PRD v2.39) ----------
// Bản sao luật `postmortem_requirement` của backend (src/services/postmortem.py) CHỈ để mock backend tính đúng; màn
// thật đọc `review_status` / `required_reason` backend gửi.
const REQUIRED_SEVERITIES: ReadonlySet<Severity> = new Set(["critical", "error"]);
export const POSTMORTEM_MIN_MINUTES = 15;

export function postmortemRequirement(
  inc: Pick<Incident, "status" | "severity" | "opened_at" | "resolved_at" | "timeline">,
): string | null {
  if (inc.status === "failed" || inc.status === "rejected" || inc.status === "expired") {
    return `Incident kết thúc ở trạng thái ${inc.status}`;
  }
  if (inc.timeline.some((e) => e.kind === "proposal_submitted")) return "Có đề xuất khắc phục đã gửi Team Lead duyệt (HITL)";
  if (REQUIRED_SEVERITIES.has(inc.severity) && inc.resolved_at) {
    const minutes = Math.floor((Date.parse(inc.resolved_at) - Date.parse(inc.opened_at)) / 60_000);
    if (minutes >= POSTMORTEM_MIN_MINUTES) {
      return `${inc.severity === "critical" ? "SEV0" : "SEV1"} kéo dài ${minutes} phút (≥ ${POSTMORTEM_MIN_MINUTES} phút)`;
    }
  }
  return null;
}

/**
 * Cùng luật với `derive_review_status` của backend: tính từ trạng thái incident, revision mới nhất, lần review cuối và
 * luật có bắt buộc post-mortem không (`required`, mặc định có).
 */
export function deriveReviewStatus(
  status: IncidentStatus,
  latestRevision: number,
  reviews: readonly PostMortemReview[],
  required = true,
): ReviewStatus {
  if (!isIncidentEnded(status)) return "not_ended";
  const last = reviews.at(-1);
  if (latestRevision <= 0) {
    if (last?.action === "waive") return "not_required";
    if (last?.action === "require") return "pending";
    return required ? "pending" : "not_required";
  }
  if (last?.action === "close") return "closed";
  if (last?.action === "return" && latestRevision <= (last.revision ?? 0)) return "changes_requested";
  return "in_review";
}

/**
 * `review_status` của một incident. Chưa kết thúc → not_ended; đã kết thúc mà backend không gửi trường này (hoặc dữ
 * liệu cũ còn "not_ended") → null, không đoán.
 */
export function reviewStatusOf(inc: { status: IncidentStatus; review_status?: ReviewStatus | null }): ReviewStatus | null {
  if (!isIncidentEnded(inc.status)) return "not_ended";
  return inc.review_status && inc.review_status !== "not_ended" ? inc.review_status : null;
}

export type ReviewButtons = Record<ReviewAction, boolean>;

/**
 * Nút review hiện cho người xem: chỉ Team Lead; đóng / trả lại khi `in_review`, mở lại khi `closed`; v2.39: đóng không
 * cần post-mortem khi `pending` (kể cả incident luật bắt buộc), yêu cầu post-mortem khi `not_required` chưa có bản nào.
 */
export function reviewButtons(pm: PostMortem, role: Role | null | undefined): ReviewButtons {
  const lead = role === "lead";
  const status = pm.review_status;
  return {
    close: lead && status === "in_review",
    return: lead && status === "in_review",
    reopen: lead && status === "closed",
    waive: lead && status === "pending",
    require: lead && status === "not_required",
  };
}

/** Lần review cuối (tuỳ chọn: của một loại thao tác); null nếu chưa có. */
export function lastReview(pm: PostMortem, action?: ReviewAction): PostMortemReview | null {
  const list = action ? pm.reviews.filter((r) => r.action === action) : pm.reviews;
  return list.at(-1) ?? null;
}

/** Lý do trả lại / mở lại: bắt buộc, 1–2000 ký tự sau khi bỏ khoảng trắng hai đầu. */
export function reviewReasonError(reason: string): string | null {
  const text = reason.trim();
  if (!text) return "Bắt buộc ghi lý do.";
  if (text.length > REVIEW_REASON_MAX) return `Lý do tối đa ${REVIEW_REASON_MAX.toLocaleString("vi-VN")} ký tự.`;
  return null;
}

// ---------- Hoạt động ----------

/** Việc người xem quan tâm: ai xem, gửi duyệt, duyệt / từ chối, hệ thống thực thi, cả lần bị chặn. */
export interface ActivityRow {
  id: number;
  at: string;
  actor: string;
  role: string | null;
  /** Mã action gốc (ActionBadge tự đổi sang nhãn). */
  action: string;
  label: string;
  outcome: AuditOutcome;
  /** Lý do / chi tiết ngắn: lý do từ chối, mã bị chặn, kết quả thực thi. */
  note: string | null;
  target: string | null;
}

export function toActivityRow(r: AuditRecord): ActivityRow {
  return {
    id: r.id,
    at: r.at,
    actor: r.actor,
    role: roleLabel(r),
    action: r.action,
    label: actionLabel(r.action),
    outcome: r.outcome,
    note: reasonOf(r) ?? summaryOf(r),
    target: r.target,
  };
}

/** Mới nhất trước, cùng thứ tự với trang Nhật ký audit. Backend đã lọc theo incident; ở đây chỉ đổi dạng + sắp xếp. */
export function activityRows(log: AuditLog | null | undefined): ActivityRow[] {
  if (!log) return [];
  return log.items
    .map(toActivityRow)
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at) || b.id - a.id);
}
