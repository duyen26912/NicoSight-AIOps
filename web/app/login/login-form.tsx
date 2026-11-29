"use client";

// Form đăng nhập 3 tài khoản cố định (MVP-05). Backend: POST /api/v1/auth/login đặt cookie httpOnly.
import { Loader2Icon, LockIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api";
import { safeNext, useAuth, USE_MOCKS } from "@/lib/auth";

function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === "INVALID_CREDENTIALS") return "Sai tên đăng nhập hoặc mật khẩu.";
    if (e.code === "VALIDATION_ERROR") return "Nhập tên đăng nhập và mật khẩu.";
    if (e.status >= 500) return "Backend đang lỗi hoặc chưa chạy. Thử lại sau.";
    return e.message;
  }
  return "Không kết nối được backend.";
}

export function LoginForm({ next }: { next?: string }) {
  const router = useRouter();
  const { user, login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const target = safeNext(next);

  // Đã có phiên hợp lệ (backend xác nhận qua /auth/me) → không cần đăng nhập lại.
  useEffect(() => {
    if (!user) return;
    // G4-25: next=/api/v1/auth/continue?rd=... (quay lại Grafana / Prometheus / Jaeger trên subdomain khác) là route
    // backend, không phải trang Next → điều hướng cứng để trình duyệt theo 302 của backend.
    if (target.startsWith("/api/")) window.location.assign(target);
    else router.replace(target);
  }, [user, target, router]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      // điều hướng do effect ở trên (user đổi)
    } catch (err) {
      setError(errorText(err));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="w-full max-w-sm">
      <CardHeader>
        <div className="mb-2 flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground">
          <LockIcon className="size-5" />
        </div>
        <CardTitle className="text-lg">Đăng nhập ITOPS-03</CardTitle>
        <CardDescription>Bảng điều khiển xử lý sự cố cho SRE và Team Lead.</CardDescription>
      </CardHeader>
      <form onSubmit={onSubmit} noValidate>
        <CardContent className="flex flex-col gap-4">
          {error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            >
              {error}
            </div>
          )}
          <div className="flex flex-col gap-1.5">
            <label htmlFor="username" className="text-sm font-medium">
              Tên đăng nhập
            </label>
            <Input
              id="username"
              name="username"
              autoComplete="username"
              autoFocus
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="sre1"
              aria-invalid={error ? true : undefined}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-sm font-medium">
              Mật khẩu
            </label>
            <Input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={error ? true : undefined}
            />
          </div>
        </CardContent>
        <CardFooter className="mt-4 flex flex-col items-stretch gap-3 border-t bg-muted/50 py-4">
          <Button type="submit" size="lg" disabled={busy || !username.trim() || !password}>
            {busy && <Loader2Icon className="animate-spin" />}
            {busy ? "Đang đăng nhập…" : "Đăng nhập"}
          </Button>
          <p className="text-xs text-muted-foreground">
            Tài khoản: <span className="font-mono">sre1</span>, <span className="font-mono">sre2</span> (SRE) ·{" "}
            <span className="font-mono">lead1</span> (Team Lead).
            {USE_MOCKS && " Đang dùng mock: mật khẩu bất kỳ."}
          </p>
        </CardFooter>
      </form>
    </Card>
  );
}
