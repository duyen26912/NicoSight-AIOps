// Tên và vai trò hiện ở khung tài khoản cuối sidebar.
import type { Role, User } from "@/lib/types";

/** Vai trò viết đầy đủ (chỉ cho khung tài khoản; chỗ khác dùng ROLE_LABEL ngắn). */
export const ACCOUNT_ROLE_LABEL: Record<Role, string> = { sre: "Site Reliability Engineer", lead: "Team Lead" };

/** `display_name` mặc định của tài khoản chung ("SRE 1", "Team Lead") — chưa phải tên người thật. */
const PLACEHOLDER_NAME = /^(sre|lead|team lead)\s*\d*$/i;

/**
 * Tên người dùng: `display_name` khi đó là tên thật; còn là tên mặc định hoặc rỗng thì lấy theo username
 * ("lead1" → "Lead1", "sre2" → "SRE2").
 */
export function accountName(user: Pick<User, "username" | "display_name">): string {
  const name = user.display_name.trim();
  if (name && !PLACEHOLDER_NAME.test(name)) return name;
  const username = user.username;
  return /^sre\d*$/i.test(username) ? username.toUpperCase() : username.charAt(0).toUpperCase() + username.slice(1);
}
