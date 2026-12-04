// Đường dẫn đăng nhập và `safeNext` (MVP-05, G5-32), tách khỏi lib/auth.tsx ("use client") để server component dùng
// được (G5-36: trang /login kiểm phiên phía server rồi redirect, không nháy form).

export const LOGIN_PATH = "/login";
/** Trang chào mừng, ai cũng xem được (G5-32). */
export const WELCOME_PATH = "/";
/** Trang Tổng quan sau khi đăng nhập. */
export const HOME_PATH = "/dashboard";

/** Chỉ nhận đường dẫn nội bộ (chống open redirect qua ?next=https://...). */
export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return HOME_PATH;
  // Link cũ "?next=/" từng là Tổng quan: giờ "/" là trang chào mừng nên vẫn đưa vào Tổng quan.
  if (next === WELCOME_PATH || next === LOGIN_PATH || next.startsWith(`${LOGIN_PATH}?`)) return HOME_PATH;
  return next;
}
