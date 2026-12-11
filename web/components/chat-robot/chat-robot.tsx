"use client";

// Robot trợ lý nổi ở góc dưới phải mọi trang có khung app (trừ /agent và chi tiết incident, xem visibility.ts).
// Nút robot (robot-button.tsx, Robot3D): nghiêng theo con trỏ; rê chuột / chạm vào thì tiến lại gần và cười "^ ^".
// Bấm robot: mở cửa sổ chat dạng modal, nền mờ. Cửa sổ chỉ tải khi mở lần đầu (next/dynamic), không gọi API khi chưa mở.
// z-40: nằm dưới lớp phủ product tour (z-[100]) và dưới modal chat (z-50).
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { useCallback, useState } from "react";

import { RobotButton } from "./robot-button";
import type { RobotState } from "./robot-face";
import { showChatRobot } from "./visibility";

const RobotChatWindow = dynamic(() => import("./robot-chat-window"), { ssr: false });

export function ChatRobot() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [state, setState] = useState<RobotState>("idle");
  const minimize = useCallback(() => setOpen(false), []);

  if (!showChatRobot(pathname)) return null;

  const label = state === "thinking" ? "Trợ lý AI đang xử lý, bấm để xem" : "Mở Trợ lý AI";

  return (
    <>
      <RobotButton
        open={open}
        state={state}
        label={label}
        aria-haspopup="dialog"
        data-chat-robot
        onClick={() => {
          setMounted(true);
          setOpen(true);
        }}
      />
      {mounted ? <RobotChatWindow open={open} onMinimize={minimize} onClose={minimize} onStateChange={setState} /> : null}
    </>
  );
}
