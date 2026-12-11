"use client";

// Robot trợ lý nổi ở góc dưới phải mọi trang có khung app (trừ /agent và chi tiết incident, xem visibility.ts).
// Robot 3D (robot-3d.tsx): nghiêng theo con trỏ; rê chuột / chạm vào thì tiến lại gần và cười "^ ^".
// Bấm robot: mở cửa sổ chat dạng modal, nền mờ. Cửa sổ chỉ tải khi mở lần đầu (next/dynamic), không gọi API khi chưa mở.
// z-40: nằm dưới lớp phủ product tour (z-[100]) và dưới modal chat (z-50).
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { cn } from "@/lib/utils";

import { Robot3D } from "./robot-3d";
import type { RobotState } from "./robot-face";
import { showChatRobot } from "./visibility";

const RobotChatWindow = dynamic(() => import("./robot-chat-window"), { ssr: false });

export function ChatRobot() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [state, setState] = useState<RobotState>("idle");
  const [hovered, setHovered] = useState(false);
  // Đang bấm: hiện nền tròn xám phía sau robot, giữ thêm một chút sau khi nhả để kịp thấy.
  const [pressed, setPressed] = useState(false);
  const minimize = useCallback(() => setOpen(false), []);
  useEffect(() => {
    if (!pressed) return;
    const up = () => setTimeout(() => setPressed(false), 350);
    window.addEventListener("pointerup", up, { once: true });
    window.addEventListener("pointercancel", up, { once: true });
    return () => {
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [pressed]);

  if (!showChatRobot(pathname)) return null;

  const label = state === "thinking" ? "Trợ lý AI đang xử lý, bấm để xem" : "Mở Trợ lý AI";

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setMounted(true);
          setOpen(true);
          setHovered(false);
        }}
        onPointerEnter={() => setHovered(true)}
        onPointerLeave={() => setHovered(false)}
        onPointerDown={() => setPressed(true)}
        // Focus bằng bàn phím cũng như rê chuột; focus do bấm chuột thì bỏ qua (nút giữ focus sau khi đóng cửa sổ).
        onFocus={(e) => setHovered(e.currentTarget.matches(":focus-visible"))}
        onBlur={() => setHovered(false)}
        aria-label={label}
        title={label}
        aria-haspopup="dialog"
        aria-expanded={open}
        data-chat-robot
        className={cn(
          "group fixed right-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-40 size-18 rounded-full outline-none md:right-6 md:bottom-6 md:size-20",
          "transition-[scale,opacity] duration-200 ease-out focus-visible:ring-4 focus-visible:ring-ring/60 active:scale-95",
          open && "pointer-events-none scale-75 opacity-0",
        )}
      >
        {/* Nền tròn xám chỉ hiện khi bấm (và khi focus bằng bàn phím). */}
        <span
          aria-hidden
          className={cn(
            "absolute inset-0 rounded-full bg-zinc-300/70 shadow-[inset_0_2px_6px_rgb(0_0_0/0.12)] transition-[opacity,scale] duration-200 ease-out dark:bg-white/20",
            pressed ? "scale-100 opacity-100" : "scale-75 opacity-0 group-focus-visible:scale-100 group-focus-visible:opacity-100",
          )}
        />
        <Robot3D state={state} happy={hovered} near={hovered} track={!open} paused={open} distance={5.6} className="relative" />
      </button>
      {mounted ? <RobotChatWindow open={open} onMinimize={minimize} onClose={minimize} onStateChange={setState} /> : null}
    </>
  );
}
