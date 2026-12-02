// Thông báo trên chuông top bar: sinh từ danh sách incident (GET /incidents), KHÔNG có endpoint riêng.
// Mỗi incident ở các trạng thái đáng chú ý cho ra một thông báo; id = `<incident>:<status>` nên khi incident đổi trạng thái
// thì thông báo mới xuất hiện dưới dạng chưa đọc. Đã đọc / chưa đọc là tập id lưu bền trong localStorage (theo trình duyệt).
import { needsHumanAction } from "@/components/incident-display";
import type { Incident } from "@/lib/types";

export type NotificationKind = "approval" | "failed" | "resolved" | "uncertain" | "needs_human";

export interface AppNotification {
  id: string;
  kind: NotificationKind;
  title: string;
  description: string;
  /** Thời điểm sự kiện (ISO), dùng để sắp xếp và hiển thị "x phút trước". */
  at: string;
  /** Liên kết tới incident liên quan. */
  href: string;
}

export const READ_STORAGE_KEY = "nicosight.notifications.read";
/** Giữ tối đa chừng này id đã đọc để localStorage không phình mãi. */
const MAX_READ_IDS = 200;
export const MAX_NOTIFICATIONS = 8;

const KIND_BY_STATUS: Partial<Record<Incident["status"], NotificationKind>> = {
  awaiting_approval: "approval",
  failed: "failed",
  resolved: "resolved",
  uncertain: "uncertain",
};

function serviceLabel(inc: Incident): string {
  return inc.services.length ? inc.services.join(", ") : "Chưa rõ service";
}

/** Dựng thông báo từ incident, mới nhất trước, tối đa MAX_NOTIFICATIONS. */
export function deriveNotifications(incidents: readonly Incident[]): AppNotification[] {
  const out: AppNotification[] = [];
  for (const inc of incidents) {
    const base0 = KIND_BY_STATUS[inc.status];
    if (!base0) continue;
    // G5-20: status vẫn `uncertain` nhưng đã xác định nguyên nhân (rca.no_action) → thông báo "Cần người xử lý".
    const kind: NotificationKind = needsHumanAction(inc) ? "needs_human" : base0;
    const base = { id: `${inc.id}:${inc.status}`, kind, href: `/incidents/${inc.id}` };
    const where = serviceLabel(inc);
    if (kind === "approval") {
      out.push({ ...base, title: "Đề xuất đang chờ duyệt", description: `${where}: cần Team Lead duyệt hành động khắc phục.`, at: inc.last_alert_at });
    } else if (kind === "failed") {
      out.push({ ...base, title: "Thực thi khắc phục thất bại", description: `${where}: cần xử lý thủ công.`, at: inc.last_alert_at });
    } else if (kind === "needs_human") {
      out.push({ ...base, title: "Cần người xử lý", description: `${where}: đã xác định nguyên nhân, không có thao tác an toàn để tự động.`, at: inc.last_alert_at });
    } else if (kind === "uncertain") {
      out.push({ ...base, title: "Chẩn đoán chưa chắc chắn", description: `${where}: agent chưa kết luận được nguyên nhân gốc.`, at: inc.last_alert_at });
    } else {
      out.push({ ...base, title: "Incident đã được xử lý", description: `${where}: đã khôi phục.`, at: inc.resolved_at ?? inc.last_alert_at });
    }
  }
  return out.sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, MAX_NOTIFICATIONS);
}

export function unreadCount(items: readonly AppNotification[], read: ReadonlySet<string>): number {
  return items.reduce((n, it) => n + (read.has(it.id) ? 0 : 1), 0);
}

/** Đánh dấu một thông báo đã đọc (không đổi tập gốc). */
export function markRead(read: ReadonlySet<string>, id: string): Set<string> {
  const next = new Set(read);
  next.add(id);
  return next;
}

/** Đánh dấu mọi thông báo đang hiển thị đã đọc; danh sách giữ nguyên. */
export function markAllRead(read: ReadonlySet<string>, items: readonly AppNotification[]): Set<string> {
  const next = new Set(read);
  for (const it of items) next.add(it.id);
  return next;
}

/** Đọc tập id đã đọc từ chuỗi JSON đã lưu; dữ liệu hỏng thì coi như rỗng. */
export function parseReadIds(raw: string | null): Set<string> {
  if (!raw) return new Set();
  try {
    const v: unknown = JSON.parse(raw);
    return new Set(Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
  } catch {
    return new Set();
  }
}

/** Chuỗi để lưu: cắt bớt id cũ nhất khi vượt giới hạn (Set giữ thứ tự thêm vào). */
export function serializeReadIds(read: ReadonlySet<string>): string {
  return JSON.stringify([...read].slice(-MAX_READ_IDS));
}

/** "Vừa xong", "15 phút trước", "2 giờ trước", "3 ngày trước". */
export function formatRelative(iso: string, now: number = Date.now()): string {
  const diff = Math.max(0, now - Date.parse(iso));
  const min = Math.floor(diff / 60_000);
  if (min < 1) return "Vừa xong";
  if (min < 60) return `${min} phút trước`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} giờ trước`;
  return `${Math.floor(h / 24)} ngày trước`;
}
