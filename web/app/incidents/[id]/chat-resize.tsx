"use client";

// Kéo đổi bề rộng khung Trợ lý AI khi ghim cột phải (07/12, ngoài scope G6-17). Mép trái của khung là tay nắm: kéo
// chuột / chạm, phím ←/→ (Shift: bước lớn), Home hoặc bấm đúp để về mặc định. Bề rộng lưu localStorage theo trình duyệt.
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

import { cn } from "@/lib/utils";

const WIDTH_KEY = "itops.incident-chat.width";
export const CHAT_MIN_WIDTH = 320;
/** Nội dung chính giữ tối thiểu chừng này (px) để card không vỡ. */
export const MAIN_MIN_WIDTH = 480;
const STEP = 16;
const BIG_STEP = 64;

/** Bề rộng hợp lệ trong cửa sổ hiện tại: ≥ 320 px, ≤ 60% cửa sổ và chừa ≥ 480 px cho nội dung chính. */
export function clampChatWidth(px: number, viewport: number): number {
  const max = Math.max(CHAT_MIN_WIDTH, Math.min(viewport * 0.6, viewport - MAIN_MIN_WIDTH));
  return Math.round(Math.min(Math.max(px, CHAT_MIN_WIDTH), max));
}

/** Bề rộng người dùng đã chọn (px) hoặc null = mặc định của CSS; `resizing` để tắt chuyển động khi đang kéo. */
export function useChatWidth() {
  const [width, setWidthState] = useState<number | null>(null);
  const [resizing, setResizing] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        const saved = Number(window.localStorage.getItem(WIDTH_KEY));
        if (saved > 0) setWidthState(clampChatWidth(saved, window.innerWidth));
      } catch {
        // localStorage bị chặn: dùng mặc định.
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);
  // Thu nhỏ cửa sổ: kẹp lại để nội dung chính không bị ép.
  useEffect(() => {
    if (width === null) return;
    const onResize = () => setWidthState((w) => (w === null ? w : clampChatWidth(w, window.innerWidth)));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [width]);
  const setWidth = useCallback((px: number | null) => {
    const next = px === null ? null : clampChatWidth(px, window.innerWidth);
    setWidthState(next);
    try {
      if (next === null) window.localStorage.removeItem(WIDTH_KEY);
      else window.localStorage.setItem(WIDTH_KEY, String(next));
    } catch {
      // Vẫn đổi trong trang nếu không lưu được.
    }
  }, []);
  return { width, setWidth, resizing, setResizing };
}

/** Tay nắm ở mép trái khung chat ghim. `panelRef` = khung (đo mép phải và bề rộng hiện tại). */
export function ChatResizeHandle({
  panelRef,
  width,
  setWidth,
  setResizing,
}: {
  panelRef: RefObject<HTMLElement | null>;
  width: number | null;
  setWidth: (px: number | null) => void;
  setResizing: (v: boolean) => void;
}) {
  const dragging = useRef(false);
  const current = () => width ?? panelRef.current?.getBoundingClientRect().width ?? CHAT_MIN_WIDTH;
  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label="Kéo để đổi bề rộng khung trợ lý AI"
      aria-valuemin={CHAT_MIN_WIDTH}
      aria-valuenow={width ?? undefined}
      tabIndex={0}
      title="Kéo để đổi bề rộng · bấm đúp để về mặc định"
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        dragging.current = true;
        setResizing(true);
      }}
      onPointerMove={(e) => {
        if (!dragging.current) return;
        const right = panelRef.current?.getBoundingClientRect().right ?? window.innerWidth;
        setWidth(right - e.clientX);
      }}
      onPointerUp={(e) => {
        dragging.current = false;
        setResizing(false);
        e.currentTarget.releasePointerCapture(e.pointerId);
      }}
      onPointerCancel={() => {
        dragging.current = false;
        setResizing(false);
      }}
      onDoubleClick={() => setWidth(null)}
      onKeyDown={(e) => {
        const step = e.shiftKey ? BIG_STEP : STEP;
        if (e.key === "ArrowLeft") setWidth(current() + step);
        else if (e.key === "ArrowRight") setWidth(current() - step);
        else if (e.key === "Home") setWidth(null);
        else return;
        e.preventDefault();
      }}
      className={cn(
        // Vùng bắt 8px ở mép trái (trong khung: khung cắt overflow); vạch mảnh hiện khi rê / kéo / focus.
        "group absolute inset-y-0 left-0 z-10 w-2 cursor-col-resize touch-none outline-none",
      )}
    >
      <span
        aria-hidden
        className="absolute inset-y-0 left-0 w-0.5 bg-transparent transition-colors group-hover:bg-primary/50 group-focus-visible:bg-primary group-active:bg-primary"
      />
    </div>
  );
}
