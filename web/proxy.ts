// Chặn route khi chưa đăng nhập (MVP-05). Next.js 16: Middleware đổi tên thành Proxy.
// Chỉ kiểm tra lạc quan: có cookie session hay không (cookie httpOnly do backend đặt qua rewrite /api).
// Chữ ký / hạn của cookie do backend kiểm (GET /auth/me, require_role); lib/auth.tsx xử lý khi 401.
import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIE = "itops_session"; // khớp src/services/auth.py

export function proxy(request: NextRequest) {
  if (process.env.NEXT_PUBLIC_USE_MOCKS === "1") return NextResponse.next();
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();

  const { pathname, search } = request.nextUrl;
  // Trang chào mừng công khai (G5-32).
  if (pathname === "/") return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.search = `?next=${encodeURIComponent(pathname + search)}`;
  return NextResponse.redirect(url);
}

export const config = {
  // Bỏ qua /api (rewrite sang backend), /login, /version (smoke test CD, G4-18), file tĩnh của Next và ảnh trong public/.
  matcher: ["/((?!api/|login|version$|_next/static|_next/image|favicon\\.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
