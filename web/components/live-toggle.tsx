"use client";

// Nút Live / Pause ở top bar (spec F1 LiveToggle, D5): Button + aria-pressed, không thêm primitive mới.
// Live: chấm xanh = WebSocket đang nối (realtime); chấm vàng = đang poll dự phòng (mất WS hoặc chế độ mock).
// Pause: không gửi request định kỳ nào trên mọi màn; nút "Làm mới" của từng trang vẫn dùng được.
import { PauseIcon, PlayIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { USE_MOCKS } from "@/lib/auth";
import { useLiveUpdates, useRealtimeConnected } from "@/lib/live-updates";
import { cn } from "@/lib/utils";

/**
 * Chấm trạng thái cập nhật — dấu hiệu riêng của NicoSight (unslop signature), cùng một chấm ở nút Live và cạnh dòng
 * "cập nhật lúc …": xanh lá = realtime (WebSocket), vàng = poll dự phòng / mock, xám = đã tạm dừng. Không nhấp nháy.
 */
export function LiveDot({ className }: { className?: string }) {
  const { live } = useLiveUpdates();
  const connected = useRealtimeConnected();
  return (
    <span
      className={cn("inline-block size-2 shrink-0 rounded-full", !live ? "bg-muted-foreground/50" : connected ? "bg-success" : "bg-warning", className)}
      aria-hidden
    />
  );
}

export function LiveToggle() {
  const { live, setLive } = useLiveUpdates();
  const connected = useRealtimeConnected();
  const hint = !live
    ? "Đang tạm dừng: không tự cập nhật. Bấm để bật lại."
    : connected
      ? "Realtime qua WebSocket, poll dự phòng 30 giây. Bấm để tạm dừng."
      : USE_MOCKS
        ? "Chế độ mock: tự làm mới theo chu kỳ. Bấm để tạm dừng."
        : "Chưa kết nối WebSocket: đang tự làm mới theo chu kỳ. Bấm để tạm dừng.";

  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={live}
            aria-label={live ? "Tự cập nhật đang bật — bấm để tạm dừng" : "Tự cập nhật đang tạm dừng — bấm để bật lại"}
            onClick={() => setLive(!live)}
            className="gap-1.5 text-muted-foreground"
          />
        }
      >
        {live ? (
          <>
            <LiveDot />
            <span className="hidden sm:inline">Trực tiếp</span>
            <PauseIcon className="size-3.5" aria-hidden />
          </>
        ) : (
          <>
            <LiveDot />
            <span className="hidden sm:inline">Đã tạm dừng</span>
            <PlayIcon className="size-3.5" aria-hidden />
          </>
        )}
      </TooltipTrigger>
      <TooltipContent>{hint}</TooltipContent>
    </Tooltip>
  );
}
