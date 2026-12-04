// Kiểm phiên phía server (G5-36): trang /login hỏi backend GET /auth/me bằng cookie phiên của request. Hợp lệ thì
// trang redirect luôn (không render form rồi mới chuyển trang ở client → không nháy). Chỉ dùng trong server component.
// Lỗi / hết giờ / 401 = coi như chưa đăng nhập: form hiện như cũ, lib/auth.tsx vẫn kiểm lại ở client.
import { cookies } from "next/headers";

const SESSION_COOKIE = "itops_session"; // khớp src/services/auth.py, proxy.ts
const TIMEOUT_MS = 1500;
// Nướng lúc build qua next.config `env` (image runtime không có biến BACKEND_URL), cùng giá trị với rewrite /api.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function hasValidSession(): Promise<boolean> {
  if (process.env.NEXT_PUBLIC_USE_MOCKS === "1") return false;
  const session = (await cookies()).get(SESSION_COOKIE);
  if (!session?.value) return false;
  try {
    const res = await fetch(`${BACKEND_URL}/api/v1/auth/me`, {
      headers: { cookie: `${SESSION_COOKIE}=${session.value}` },
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return res.ok;
  } catch {
    return false;
  }
}
