// Nhãn tiếng Việt + màu cho màn Audit log (MVP-16), theo "Quy ước giao diện" (docs/g1/03_wireframe_ui_flow.md §3):
// đỏ = bị chặn · cam = lỗi · xanh lá = thành công · tím = thực thi · vàng = từ chối / hết hạn.
// Backend chỉ có `actor, action, target, outcome, detail` (src/models/audit.py); vai trò, loại resource và lý do
// được suy ra ở đây từ `detail` / tiền tố `target` — không đổi contract.
import { ROLE_LABEL } from "@/lib/auth";
import type { AuditRecord, Role } from "@/lib/types";

export type AuditOutcome = AuditRecord["outcome"];

export const OUTCOME_ORDER: AuditOutcome[] = ["ok", "blocked", "error"];

export const OUTCOME_LABEL: Record<AuditOutcome, string> = {
  ok: "Thành công",
  blocked: "Bị chặn",
  error: "Lỗi",
};

export const OUTCOME_CLASS: Record<AuditOutcome, string> = {
  ok: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  blocked: "border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200",
  error: "border-orange-300 bg-orange-50 text-orange-800 dark:border-orange-800 dark:bg-orange-950 dark:text-orange-200",
};

/** Action backend đang ghi (grep `audit.append` trong src/). Action lạ vẫn hiện nguyên mã. */
export const ACTION_LABEL: Record<string, string> = {
  "auth.login": "Đăng nhập",
  "auth.logout": "Đăng xuất",
  "proposal.create": "Tạo đề xuất",
  "proposal.submit": "Gửi duyệt",
  "proposal.approve": "Duyệt",
  "proposal.reject": "Từ chối",
  "proposal.expire": "Đề xuất hết hạn",
  "executor.run": "Thực thi",
  "chaos.inject": "Tạo sự cố",
  "chaos.reset": "Gỡ sự cố",
  "chaos.expire": "Sự cố hết hạn",
};

export function actionLabel(action: string): string {
  return ACTION_LABEL[action] ?? action;
}

/** Hành động quan trọng của luồng HITL được tô màu riêng để nhìn ra ngay trong bảng. */
const ACTION_CLASS: Record<string, string> = {
  "proposal.approve": "border-emerald-300 text-emerald-800 dark:border-emerald-700 dark:text-emerald-200",
  "proposal.reject": "border-amber-300 text-amber-900 dark:border-amber-700 dark:text-amber-200",
  "proposal.expire": "border-amber-300 text-amber-900 dark:border-amber-700 dark:text-amber-200",
  "executor.run": "border-violet-300 text-violet-800 dark:border-violet-700 dark:text-violet-200",
  "chaos.inject": "border-sky-300 text-sky-800 dark:border-sky-700 dark:text-sky-200",
};

export function actionClass(action: string): string {
  return ACTION_CLASS[action] ?? "";
}

export type ResourceType = "proposal" | "incident" | "workload" | "chaos" | "account" | "other";

export const RESOURCE_ORDER: ResourceType[] = ["proposal", "incident", "workload", "chaos", "account", "other"];

export const RESOURCE_LABEL: Record<ResourceType, string> = {
  proposal: "Đề xuất",
  incident: "Incident",
  workload: "Workload",
  chaos: "Sự cố chaos",
  account: "Tài khoản",
  other: "Khác",
};

/** Loại resource theo tiền tố `target`: p_… = proposal · inc-… = incident · kind/name = workload k8s. */
export function resourceType(r: Pick<AuditRecord, "action" | "target">): ResourceType {
  const t = r.target ?? "";
  if (t.startsWith("p_")) return "proposal";
  if (t.startsWith("inc-")) return "incident";
  if (t.includes("/")) return "workload";
  if (r.action.startsWith("chaos.")) return "chaos";
  if (r.action.startsWith("auth.")) return "account";
  return "other";
}

const SYSTEM_ACTORS = new Set(["system", "agent", "alertmanager"]);

/** Vai trò lúc thao tác: backend ghi vào `detail.role` khi biết; actor hệ thống không có vai trò người dùng. */
export function roleLabel(r: Pick<AuditRecord, "actor" | "detail">): string | null {
  const role = r.detail.role;
  if (typeof role === "string") return ROLE_LABEL[role as Role] ?? role;
  if (SYSTEM_ACTORS.has(r.actor)) return "Hệ thống";
  return null;
}

function str(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v : null;
}

/** Lý do: mã lỗi policy khi bị chặn, lý do từ chối, hoặc ghi chú khi duyệt. */
export function reasonOf(r: Pick<AuditRecord, "detail">): string | null {
  const d = r.detail;
  const code = str(d.code);
  const message = str(d.message);
  if (code) return message ? `${code}: ${message}` : code;
  return str(d.reason) ?? str(d.comment) ?? message;
}

/** Incident liên quan (để mở màn chi tiết): target là incident, hoặc `detail.incident_id`. */
export function incidentOf(r: Pick<AuditRecord, "target" | "detail">): string | null {
  if (r.target?.startsWith("inc-")) return r.target;
  return str(r.detail.incident_id);
}

/** Một dòng tóm tắt cho bảng; đầy đủ xem ở drawer chi tiết. */
export function summaryOf(r: AuditRecord): string | null {
  const reason = reasonOf(r);
  if (reason) return reason;
  const d = r.detail;
  const parts: string[] = [];
  const action = str(d.action);
  if (action) parts.push(action);
  const status = str(d.status);
  if (status) parts.push(status);
  const requester = str(d.requester);
  if (requester) parts.push(`người đề xuất ${requester}`);
  const chaos = str(d.chaos_id);
  if (chaos) parts.push(chaos);
  const recheck = d.recheck as { policy?: string; dry_run?: string } | undefined;
  if (recheck && typeof recheck === "object") parts.push(`policy ${recheck.policy ?? "?"} · dry-run ${recheck.dry_run ?? "?"}`);
  const incident = incidentOf(r);
  if (incident && incident !== r.target) parts.push(incident);
  return parts.length ? parts.join(" · ") : null;
}

const pad = (n: number) => n.toString().padStart(2, "0");

/** "dd/mm/yyyy hh:mm:ss" giờ địa phương, cho drawer chi tiết. */
export function formatFull(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}
