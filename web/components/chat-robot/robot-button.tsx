"use client";

// Nút robot trợ lý (Robot3D) ở góc dưới phải: dùng chung cho robot nổi toàn app (chat-robot.tsx, mở modal) và trang chi
// tiết incident (mở khung chat của incident ở cột / ngăn bên phải). Rê chuột / focus bằng bàn phím thì robot tiến lại gần
// và cười; đang bấm thì hiện nền tròn xám phía sau. `open`: khung chat đang mở → robot thu nhỏ, mờ đi và không bấm được.
import { useEffect, useState, type ComponentProps, type Ref } from "react";

import { cn } from "@/lib/utils";

import { Robot3D } from "./robot-3d";
import type { RobotState } from "./robot-face";

type Props = Omit<ComponentProps<"button">, "children" | "ref"> & {
  open: boolean;
  state?: RobotState;
  label: string;
  ref?: Ref<HTMLButtonElement>;
};

export function RobotButton({ open, state = "idle", label, className, onClick, ref, ...rest }: Props) {
  const [hovered, setHovered] = useState(false);
  // Đang bấm: hiện nền tròn xám phía sau robot, giữ thêm một chút sau khi nhả để kịp thấy.
  const [pressed, setPressed] = useState(false);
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

  return (
    <button
      ref={ref}
      type="button"
      {...rest}
      onClick={(e) => {
        setHovered(false);
        onClick?.(e);
      }}
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => setHovered(false)}
      onPointerDown={() => setPressed(true)}
      // Focus bằng bàn phím cũng như rê chuột; focus do bấm chuột thì bỏ qua (nút giữ focus sau khi đóng cửa sổ).
      onFocus={(e) => setHovered(e.currentTarget.matches(":focus-visible"))}
      onBlur={() => setHovered(false)}
      aria-label={label}
      title={label}
      aria-expanded={open}
      className={cn(
        "group fixed right-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-40 size-18 rounded-full outline-none md:right-6 md:bottom-6 md:size-20",
        "transition-[scale,opacity] duration-200 ease-out focus-visible:ring-4 focus-visible:ring-ring/60 active:scale-95",
        open && "pointer-events-none scale-75 opacity-0",
        className,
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
  );
}
