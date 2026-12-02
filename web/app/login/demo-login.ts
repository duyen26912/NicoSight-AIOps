// Đăng nhập nhanh cho buổi demo (G5-24, backend G5-23): logic ẩn / hiện khối nút, tách khỏi component để test.
import { ApiError } from "@/lib/api";
import { ROLE_LABEL } from "@/lib/auth";
import type { DemoLoginInfo, User } from "@/lib/types";
import { formatDateTime } from "@/lib/version";

/** Tài khoản hiện nút. Rỗng (ẩn cả khối) khi tắt, thiếu dữ liệu, hoặc `until` đã qua (trang mở lâu hơn hạn bật). */
export function demoAccounts(info: DemoLoginInfo | null | undefined, now: number = Date.now()): User[] {
  if (!info?.enabled || !info.until) return [];
  const until = new Date(info.until).getTime();
  if (Number.isNaN(until) || until <= now) return [];
  return info.accounts;
}

/** Chữ trên nút: tên hiển thị kèm role, vd. "SRE 1 · SRE", "Team Lead · Team Lead" thì chỉ ghi một lần. */
export function demoButtonLabel(user: User): string {
  const role = ROLE_LABEL[user.role];
  const name = user.display_name || user.username;
  return name === role ? name : `${name} · ${role}`;
}

/** "Chế độ demo, tự tắt lúc 18/12 23:59." theo giờ máy xem; null khi `until` hỏng. */
export function demoUntilNote(until: string | null, timeZone?: string): string | null {
  const at = formatDateTime(until, timeZone);
  return at ? `Chế độ demo, tự tắt lúc ${at}.` : null;
}

/** 404 = tính năng vừa tắt (hết hạn hoặc đã gỡ cấu hình) giữa lúc trang đang mở: ẩn khối nút thay vì báo lỗi. */
export function demoLoginTurnedOff(e: unknown): boolean {
  return e instanceof ApiError && e.status === 404;
}
