"use client";

// G5-25: widget Cloudflare Turnstile trên trang login (chỉ hiện khi GET /auth/turnstile báo bật, tức production).
// Nạp api.js một lần ở chế độ render=explicit rồi turnstile.render() vào div. Token dùng được một lần và hết hạn sau
// 300 s: form gọi `reset()` khi đăng nhập thất bại (G5-36); widget tự làm mới khi hết hạn (refresh-expired: auto).
import { useEffect, useImperativeHandle, useRef, type Ref } from "react";

import { TURNSTILE_ACTION } from "./turnstile";

const SCRIPT_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

interface TurnstileApi {
  render: (el: HTMLElement, options: Record<string, unknown>) => string | undefined;
  reset: (widgetId?: string) => void;
  remove: (widgetId?: string) => void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let scriptPromise: Promise<TurnstileApi> | null = null;

/** Nạp api.js một lần cho cả trang; lỗi mạng thì lần sau thử nạp lại. */
function loadTurnstile(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  scriptPromise ??= new Promise<TurnstileApi>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT_SRC;
    script.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error("turnstile missing")));
    script.onerror = () => {
      scriptPromise = null;
      script.remove();
      reject(new Error("turnstile script failed"));
    };
    document.head.appendChild(script);
  });
  return scriptPromise;
}

export interface TurnstileHandle {
  /** Bỏ token cũ, xin token mới (token chỉ dùng được một lần). */
  reset: () => void;
}

interface Props {
  siteKey: string;
  /** Token mới; null khi hết hạn hoặc lỗi. */
  onToken: (token: string | null) => void;
  /** Không nạp / chạy được widget (mạng chặn challenges.cloudflare.com, lỗi phía Cloudflare). */
  onError: () => void;
  ref?: Ref<TurnstileHandle>;
}

export function TurnstileWidget({ siteKey, onToken, onError, ref }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const widgetId = useRef<string | undefined>(undefined);
  // Callback mới nhất, không render lại widget khi component cha render lại.
  const callbacks = useRef({ onToken, onError });
  useEffect(() => {
    callbacks.current = { onToken, onError };
  });

  useImperativeHandle(ref, () => ({
    reset() {
      callbacks.current.onToken(null);
      if (widgetId.current !== undefined) window.turnstile?.reset(widgetId.current);
    },
  }), []);

  useEffect(() => {
    let cancelled = false;
    loadTurnstile()
      .then((ts) => {
        if (cancelled || !container.current) return;
        widgetId.current = ts.render(container.current, {
          sitekey: siteKey,
          action: TURNSTILE_ACTION,
          theme: "light", // trang login luôn sáng
          size: "flexible",
          language: "vi",
          "refresh-expired": "auto",
          callback: (token: string) => callbacks.current.onToken(token),
          "expired-callback": () => callbacks.current.onToken(null),
          "error-callback": () => {
            callbacks.current.onToken(null);
            callbacks.current.onError();
          },
        });
      })
      .catch(() => !cancelled && callbacks.current.onError());
    return () => {
      cancelled = true;
      if (widgetId.current !== undefined) window.turnstile?.remove(widgetId.current);
      widgetId.current = undefined;
    };
  }, [siteKey]);

  return <div ref={container} className="min-h-[65px] w-full" />;
}
