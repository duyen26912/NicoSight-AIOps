"use client";

// Form đăng nhập 3 tài khoản cố định (MVP-05). Backend: POST /api/v1/auth/login đặt cookie httpOnly.
// G5-24: khối "Đăng nhập nhanh (demo)" chỉ hiện khi GET /auth/demo-login báo đang bật (G5-23, tự tắt theo mốc `until`).
// G5-25: widget Cloudflare Turnstile khi GET /auth/turnstile báo bật (chỉ production); token gửi kèm cả đăng nhập bằng
// mật khẩu lẫn nút demo, dùng một lần nên widget được reset sau mỗi lần gửi.
import { EyeIcon, EyeOffIcon, Loader2Icon, LockIcon, ShieldCheckIcon, UserIcon, ZapIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { fetchDemoLogin, fetchTurnstile, safeNext, useAuth } from "@/lib/auth";
import type { DemoLoginInfo, TurnstileInfo } from "@/lib/types";

import { demoAccounts, demoButtonLabel, demoLoginTurnedOff, demoUntilNote } from "./demo-login";

import { hasLoginErrors, loginFailure, validateLogin, type LoginErrors } from "./login-errors";
import { captchaBlock, turnstileSiteKey } from "./turnstile";
import { TurnstileWidget, type TurnstileHandle } from "./turnstile-widget";

const LABEL = "text-[15px] font-semibold text-foreground";
const INPUT =
  "h-11 w-full rounded-lg border border-input bg-card pl-10 text-[15px] text-foreground outline-none transition-colors placeholder:font-normal placeholder:text-muted-foreground focus:border-ring focus:ring-3 focus:ring-ring/30 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/15 aria-invalid:focus:border-destructive aria-invalid:focus:ring-destructive/25";
const FIELD_ICON = "pointer-events-none absolute top-1/2 left-3 size-4.5 -translate-y-1/2 text-muted-foreground";
const FOCUS_RING = "outline-none focus-visible:ring-3 focus-visible:ring-ring/50";

const FIELD_ERROR = "text-sm leading-5 font-medium text-destructive";

export function LoginForm({ next }: { next?: string }) {
  const router = useRouter();
  const { user, login, demoLogin } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showForgot, setShowForgot] = useState(false);
  const [errors, setErrors] = useState<LoginErrors>({});
  /** Tăng mỗi lần đăng nhập không được: đổi key của tiêu đề để chạy lại hiệu ứng rung. */
  const [shakes, setShakes] = useState(0);
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState<DemoLoginInfo | null>(null);
  /** Tài khoản demo đang đăng nhập (nút đó có spinner, cả khối bị khoá). */
  const [demoBusy, setDemoBusy] = useState<string | null>(null);
  const [turnstile, setTurnstile] = useState<TurnstileInfo | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [captchaBroken, setCaptchaBroken] = useState(false);
  const turnstileRef = useRef<TurnstileHandle>(null);
  const usernameRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const target = safeNext(next);

  // Đã có phiên hợp lệ (backend xác nhận qua /auth/me) → không cần đăng nhập lại.
  useEffect(() => {
    if (!user) return;
    // G4-25: next=/api/v1/auth/continue?rd=... (quay lại Grafana / Prometheus / Jaeger trên subdomain khác) là route
    // backend, không phải trang Next → điều hướng cứng để trình duyệt theo 302 của backend.
    if (target.startsWith("/api/")) window.location.assign(target);
    else router.replace(target);
  }, [user, target, router]);

  // G5-24: đọc lúc chạy (cùng image cho testing và production). Lỗi bất kỳ = coi như tắt, form thường vẫn dùng được.
  useEffect(() => {
    let cancelled = false;
    fetchDemoLogin()
      .then((info) => !cancelled && setDemo(info))
      .catch(() => !cancelled && setDemo(null));
    return () => {
      cancelled = true;
    };
  }, []);

  // G5-25: lỗi bất kỳ = coi như tắt (backend chết thì đằng nào cũng không đăng nhập được).
  useEffect(() => {
    let cancelled = false;
    fetchTurnstile()
      .then((info) => !cancelled && setTurnstile(info))
      .catch(() => !cancelled && setTurnstile(null));
    return () => {
      cancelled = true;
    };
  }, []);

  const siteKey = turnstileSiteKey(turnstile);
  const quickAccounts = demoAccounts(demo);
  const untilNote = demoUntilNote(demo?.until ?? null);
  const pending = busy || demoBusy !== null;

  /** Token Turnstile cho lần gửi này (null khi tắt); widget reset ngay vì token chỉ dùng được một lần. */
  function takeCaptchaToken(): string | null {
    const token = captchaToken;
    if (siteKey) turnstileRef.current?.reset();
    return token;
  }

  async function onDemoLogin(name: string) {
    const blocked = captchaBlock(siteKey, captchaToken, captchaBroken);
    if (blocked) {
      fail(blocked);
      return;
    }
    setDemoBusy(name);
    setErrors({});
    try {
      await demoLogin(name, takeCaptchaToken());
      // điều hướng do effect ở trên (user đổi)
    } catch (err) {
      if (demoLoginTurnedOff(err)) {
        setDemo(null);
        fail({ banner: "Đăng nhập nhanh vừa tắt. Đăng nhập bằng mật khẩu." });
      } else fail(loginFailure(err));
    } finally {
      setDemoBusy(null);
    }
  }

  /** Hiện lỗi, rung tiêu đề và đưa con trỏ về ô lỗi đầu tiên. */
  function fail(next: LoginErrors) {
    setErrors(next);
    setShakes((n) => n + 1);
    if (next.username !== undefined) usernameRef.current?.focus();
    else if (next.password !== undefined) passwordRef.current?.focus();
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const invalid = validateLogin(username, password);
    if (hasLoginErrors(invalid)) {
      fail(invalid);
      return;
    }
    const blocked = captchaBlock(siteKey, captchaToken, captchaBroken);
    if (blocked) {
      fail(blocked);
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await login(username.trim(), password, takeCaptchaToken());
      // điều hướng do effect ở trên (user đổi)
    } catch (err) {
      setPassword("");
      fail(loginFailure(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="w-full">
      <div className="flex -translate-y-[25px] flex-col items-center text-center">
        <h1
          key={shakes}
          className={`text-[32px] leading-tight font-bold text-balance text-foreground motion-reduce:animate-none ${shakes ? "animate-shake" : ""}`}
        >
          Chào mừng trở lại!
        </h1>
        <p className="mt-(--title-gap) text-base leading-[1.65] font-normal text-balance text-muted-foreground">
          Đăng nhập hệ thống giám sát và chẩn đoán sự cố
        </p>
      </div>

      <form onSubmit={onSubmit} noValidate className="mt-4 flex flex-col gap-3">
        {errors.banner && (
          <div role="alert" className="mb-4 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {errors.banner}
          </div>
        )}
        <div className="flex -translate-y-[15px] flex-col gap-1.5">
          <label htmlFor="username" className={LABEL}>
            Email / Tên đăng nhập
          </label>
          <div className="relative">
            <UserIcon className={FIELD_ICON} aria-hidden />
            <input
              id="username"
              name="username"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus
              required
              ref={usernameRef}
              value={username}
              onChange={(e) => {
                setUsername(e.target.value);
                setErrors((prev) => ({ ...prev, username: undefined, banner: undefined }));
              }}
              placeholder="Nhập email hoặc tên đăng nhập"
              aria-invalid={errors.username !== undefined ? true : undefined}
              aria-describedby={errors.username ? "username-error" : undefined}
              className={`${INPUT} pr-3`}
            />
          </div>
          {errors.username ? (
            <p id="username-error" role="alert" className={FIELD_ERROR}>
              {errors.username}
            </p>
          ) : null}
        </div>
        <div className="flex -translate-y-[5px] flex-col gap-1.5">
          <label htmlFor="password" className={`${LABEL} -translate-y-2.5`}>
            Mật khẩu
          </label>
          <div className="relative -translate-y-2.5">
            <LockIcon className={FIELD_ICON} aria-hidden />
            <input
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              ref={passwordRef}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setErrors((prev) => ({ ...prev, password: undefined, banner: undefined }));
              }}
              placeholder="Nhập mật khẩu"
              aria-invalid={errors.password !== undefined ? true : undefined}
              aria-describedby={errors.password ? "password-error" : undefined}
              className={`${INPUT} pr-11`}
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              aria-controls="password"
              className={`absolute top-1/2 right-1 flex size-9 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:text-foreground ${FOCUS_RING}`}
            >
              {showPassword ? <EyeOffIcon className="size-4.5" aria-hidden /> : <EyeIcon className="size-4.5" aria-hidden />}
            </button>
          </div>
          {errors.password ? (
            <p id="password-error" role="alert" className={`${FIELD_ERROR} -translate-y-2.5`}>
              {errors.password}
            </p>
          ) : null}
          {/* Backend chưa có luồng tự đặt lại mật khẩu: chỉ hiện hướng dẫn. */}
          <button
            type="button"
            onClick={() => setShowForgot((v) => !v)}
            aria-expanded={showForgot}
            className={`cursor-pointer self-end rounded-sm text-sm font-semibold text-link ${FOCUS_RING}`}
          >
            Quên mật khẩu?
          </button>
          {showForgot && (
            <p role="status" className="rounded-lg bg-accent px-3 py-2 text-sm text-foreground">
              Liên hệ quản trị viên hệ thống để được cấp lại mật khẩu.
            </p>
          )}
        </div>
        {siteKey && (
          <TurnstileWidget
            ref={turnstileRef}
            siteKey={siteKey}
            onToken={(token) => {
              setCaptchaToken(token);
              if (token) {
                setCaptchaBroken(false);
                setErrors((prev) => ({ ...prev, banner: undefined }));
              }
            }}
            onError={() => setCaptchaBroken(true)}
          />
        )}
        <button
          type="submit"
          disabled={pending}
          className={`flex h-11 w-full cursor-pointer items-center justify-center gap-2 rounded-lg bg-primary text-base font-bold text-primary-foreground shadow-sm transition-colors hover:bg-primary/85 disabled:cursor-default disabled:opacity-70 ${FOCUS_RING}`}
        >
          {busy && <Loader2Icon className="size-4.5 animate-spin" aria-hidden />}
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>

      {quickAccounts.length > 0 && (
        <section aria-labelledby="demo-login-title" className="mt-5">
          <div className="flex items-center gap-3 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            <span className="h-px flex-1 bg-border" />
            <span id="demo-login-title" className="flex items-center gap-1">
              <ZapIcon className="size-3.5" aria-hidden />
              Đăng nhập nhanh (demo)
            </span>
            <span className="h-px flex-1 bg-border" />
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2 @[22rem]:grid-cols-3">
            {quickAccounts.map((acc) => (
              <button
                key={acc.username}
                type="button"
                disabled={pending}
                onClick={() => onDemoLogin(acc.username)}
                aria-busy={demoBusy === acc.username || undefined}
                className={`flex h-10 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-primary/30 bg-accent px-2 text-sm font-semibold text-accent-foreground transition-colors hover:bg-primary/15 disabled:cursor-default disabled:opacity-60 ${FOCUS_RING}`}
              >
                {demoBusy === acc.username && <Loader2Icon className="size-4 animate-spin" aria-hidden />}
                {demoButtonLabel(acc)}
              </button>
            ))}
          </div>
          {untilNote && <p className="mt-2 text-center text-xs text-muted-foreground">{untilNote}</p>}
        </section>
      )}

      <p className="mt-4 text-center text-sm leading-5 font-normal text-balance text-muted-foreground @[25.125rem]:-mx-3 @[25.125rem]:whitespace-nowrap">
        <ShieldCheckIcon className="mr-1.5 inline size-4 align-text-bottom" aria-hidden />
        Hệ thống chỉ dành cho người dùng được cấp quyền truy cập.
      </p>
    </div>
  );
}
