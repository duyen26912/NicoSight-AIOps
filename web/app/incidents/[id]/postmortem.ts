// Logic thuần của tab Post-mortem và Hoạt động (G5-05): trạng thái "đã kết thúc", nhãn 4 phần, so sánh bản đang sửa,
// và dòng Hoạt động dựng từ audit của incident. Tách khỏi component để test không cần dựng giao diện.
import { actionLabel, reasonOf, roleLabel, summaryOf, type AuditOutcome } from "@/app/audit/display";
import type {
  AuditLog,
  AuditRecord,
  IncidentStatus,
  PostMortem,
  PostMortemMemory,
  PostMortemReview,
  PostMortemSections,
  ReviewAction,
  ReviewStatus,
  Role,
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
// Trục riêng với trạng thái incident: pending → (SRE lưu) in_review → Team Lead đóng (closed, khoá sửa) hoặc trả lại có lý
// do (changes_requested, SRE lưu lại → in_review); Team Lead mở lại bản đã đóng (bắt buộc lý do). Backend là nơi kiểm
// luật thật (src/services/postmortem.py); ở đây chỉ để ẩn / khoá nút cho đúng và để mock mô phỏng.

export const POSTMORTEM_CLOSED = "POSTMORTEM_CLOSED";
export const REVIEW_CONFLICT = "REVIEW_CONFLICT";
/** Giới hạn lý do của backend (src/models/postmortem.py::MAX_REVIEW_REASON_CHARS). */
export const REVIEW_REASON_MAX = 2000;

export const REVIEW_ACTION_LABEL: Record<ReviewAction, string> = { close: "Đóng", return: "Trả lại", reopen: "Mở lại" };

/** Cùng luật với `derive_review_status` của backend: tính từ trạng thái incident, revision mới nhất, lần review cuối. */
export function deriveReviewStatus(status: IncidentStatus, latestRevision: number, reviews: readonly PostMortemReview[]): ReviewStatus {
  if (!isIncidentEnded(status)) return "not_ended";
  if (latestRevision <= 0) return "pending";
  const last = reviews.at(-1);
  if (last?.action === "close") return "closed";
  if (last?.action === "return" && latestRevision <= last.revision) return "changes_requested";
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

export interface ReviewButtons {
  close: boolean;
  /** Lý do nút Đóng bị khoá (incident chưa `resolved`); null = bấm được. */
  closeBlocked: string | null;
  return: boolean;
  reopen: boolean;
}

/** Nút review hiện cho người xem: chỉ Team Lead; đóng / trả lại khi `in_review`, mở lại khi `closed`. */
export function reviewButtons(pm: PostMortem, incidentStatus: IncidentStatus, role: Role | null | undefined): ReviewButtons {
  const lead = role === "lead";
  const inReview = lead && pm.review_status === "in_review";
  return {
    close: inReview,
    closeBlocked: inReview && incidentStatus !== "resolved" ? "Chỉ đóng review khi incident đã xử lý (resolved)." : null,
    return: inReview,
    reopen: lead && pm.review_status === "closed",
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
