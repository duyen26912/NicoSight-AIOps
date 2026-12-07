"use client";

// Bấm prompt mẫu ở /agent (07/12): câu hỏi "bay" từ chỗ gợi ý lên đúng vị trí tin nhắn của người dùng (FLIP bằng Web
// Animations API). Màn gợi ý biến mất ngay khi có tin đầu, nên dùng một bản sao cố định trên màn hình; tin thật ẩn tới khi
// bản sao tới nơi. Người dùng chọn giảm chuyển động (prefers-reduced-motion) thì bỏ qua.
import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { createPortal } from "react-dom";

export interface FlyStart {
  text: string;
  rect: DOMRect;
  /** Màu nền / chữ / bo góc của nút gợi ý lúc bấm, để bản sao bắt đầu giống hệt nút. */
  background: string;
  color: string;
  radius: string;
}

export function flyStartFrom(el: HTMLElement, text: string): FlyStart | null {
  if (typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
  const cs = getComputedStyle(el);
  return { text, rect: el.getBoundingClientRect(), background: cs.backgroundColor, color: cs.color, radius: cs.borderRadius };
}

/** Bản sao bay tới tin người dùng mới nhất (`[data-user-bubble]` cuối cùng trong `containerRef`). */
export function FlyingPrompt({
  start,
  containerRef,
  onDone,
}: {
  start: FlyStart;
  containerRef: RefObject<HTMLElement | null>;
  onDone: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [mounted] = useState(() => typeof document !== "undefined");
  useLayoutEffect(() => {
    const el = ref.current;
    const bubbles = containerRef.current?.querySelectorAll<HTMLElement>("[data-user-bubble]");
    const target = bubbles?.[bubbles.length - 1];
    if (!el || !target) {
      onDone();
      return;
    }
    const to = target.getBoundingClientRect();
    const cs = getComputedStyle(target);
    target.style.opacity = "0";
    const from = start.rect;
    const anim = el.animate(
      [
        { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px`,
          background: start.background, color: start.color, borderRadius: start.radius },
        { left: `${to.left}px`, top: `${to.top}px`, width: `${to.width}px`, height: `${to.height}px`,
          background: cs.backgroundColor, color: cs.color, borderRadius: cs.borderRadius },
      ],
      { duration: 420, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" },
    );
    const finish = () => {
      target.style.opacity = "";
      onDone();
    };
    anim.onfinish = finish;
    anim.oncancel = finish;
    return () => anim.cancel();
  }, [start, containerRef, onDone]);
  if (!mounted) return null;
  return createPortal(
    <div
      ref={ref}
      aria-hidden
      className="pointer-events-none fixed z-50 overflow-hidden px-4 py-2.5 text-left text-sm leading-relaxed break-words whitespace-pre-wrap shadow-lg"
      style={{
        left: start.rect.left,
        top: start.rect.top,
        width: start.rect.width,
        height: start.rect.height,
        background: start.background,
        color: start.color,
        borderRadius: start.radius,
      }}
    >
      {start.text}
    </div>,
    document.body,
  );
}
