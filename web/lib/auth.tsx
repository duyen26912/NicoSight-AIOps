"use client";

// Phiên đăng nhập phía dashboard (MVP-05). Nguồn sự thật là backend: GET /auth/me đọc cookie httpOnly
// `itops_session` (JS không đọc được cookie này). proxy.ts chỉ kiểm tra lạc quan "có cookie hay không";
// hết hạn / sai chữ ký thì /auth/me trả 401 và provider chuyển về /login.
// NEXT_PUBLIC_USE_MOCKS=1: không gọi backend, user lấy từ mock (NEXT_PUBLIC_MOCK_USER=sre1 | lead1).
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";
import type { DemoLoginInfo, Role, TurnstileInfo, User } from "@/lib/types";

export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";
export const LOGIN_PATH = "/login";
/** Trang chào mừng, ai cũng xem được (G5-32). */
export const WELCOME_PATH = "/";
/** Trang Tổng quan sau khi đăng nhập. */
export const HOME_PATH = "/dashboard";

export const ROLE_LABEL: Record<Role, string> = { sre: "SRE", lead: "Team Lead" };

function mockUser(username?: string): User {
  const key = (username ?? process.env.NEXT_PUBLIC_MOCK_USER ?? "sre1") as keyof typeof mocks.me;
  return mocks.me[key] ?? mocks.me.sre1;
}

/** G5-24: trạng thái đăng nhập nhanh demo, đọc lúc chạy (không dùng NEXT_PUBLIC_*: testing và production chung image).
 *  Chế độ mock coi như đang bật để dựng UI. */
export function fetchDemoLogin(): Promise<DemoLoginInfo> {
  return USE_MOCKS ? Promise.resolve(mocks.demoLogin.enabled) : api<DemoLoginInfo>("/auth/demo-login");
}

/** G5-25: có cần widget Cloudflare Turnstile không, đọc lúc chạy (chỉ production bật). Chế độ mock dùng site key thử
 *  của Cloudflare (luôn qua) để dựng UI. */
export function fetchTurnstile(): Promise<TurnstileInfo> {
  return USE_MOCKS ? Promise.resolve(mocks.turnstile.enabled) : api<TurnstileInfo>("/auth/turnstile");
}

/** Chỉ nhận đường dẫn nội bộ (chống open redirect qua ?next=https://...). */
export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return HOME_PATH;
  // Link cũ "?next=/" từng là Tổng quan: giờ "/" là trang chào mừng nên vẫn đưa vào Tổng quan.
  if (next === WELCOME_PATH || next === LOGIN_PATH || next.startsWith(`${LOGIN_PATH}?`)) return HOME_PATH;
  return next;
}

interface AuthContextValue {
  user: User | null;
  /** true khi chưa biết đã đăng nhập hay chưa (đang gọi /auth/me lần đầu). */
  loading: boolean;
  /** `turnstileToken` (G5-25): token Cloudflare Turnstile khi trang login có widget; null khi tắt. */
  login: (username: string, password: string, turnstileToken?: string | null) => Promise<User>;
  /** G5-24: POST /auth/demo-login, không mật khẩu; backend trả 404 khi tính năng đã tắt. */
  demoLogin: (username: string, turnstileToken?: string | null) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(USE_MOCKS ? mockUser() : null);
  const [loading, setLoading] = useState(!USE_MOCKS);

  useEffect(() => {
    if (USE_MOCKS) return;
    let cancelled = false;
    api<User>("/auth/me")
      .then((u) => !cancelled && setUser(u))
      .catch(() => !cancelled && setUser(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  // Phiên không hợp lệ ở trang cần đăng nhập → về /login, nhớ trang đang mở.
  useEffect(() => {
    if (loading || user || pathname === LOGIN_PATH || pathname === WELCOME_PATH) return;
    const here = `${window.location.pathname}${window.location.search}`;
    router.replace(`${LOGIN_PATH}?next=${encodeURIComponent(here)}`);
  }, [loading, user, pathname, router]);

  const login = useCallback(async (username: string, password: string, turnstileToken?: string | null) => {
    const body = { username, password, turnstile_token: turnstileToken ?? null };
    const u = USE_MOCKS
      ? mockUser(username)
      : await api<User>("/auth/login", { method: "POST", body: JSON.stringify(body) });
    setUser(u);
    return u;
  }, []);

  const demoLogin = useCallback(async (username: string, turnstileToken?: string | null) => {
    const body = { username, turnstile_token: turnstileToken ?? null };
    const u = USE_MOCKS
      ? mockUser(username)
      : await api<User>("/auth/demo-login", { method: "POST", body: JSON.stringify(body) });
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (!USE_MOCKS) await api<void>("/auth/logout", { method: "POST" });
    } catch (e) {
      // Cookie vẫn bị xoá ở lần đăng nhập sau; không chặn người dùng rời phiên.
      if (!(e instanceof ApiError)) throw e;
    }
    setUser(null);
    router.replace(LOGIN_PATH);
  }, [router]);

  const value = useMemo(
    () => ({ user, loading, login, demoLogin, logout }),
    [user, loading, login, demoLogin, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth phải nằm trong <AuthProvider> (app/layout.tsx)");
  return ctx;
}
