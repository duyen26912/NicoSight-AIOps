"use client";

// Chỉ báo "đang cập nhật" khi tải lại (spec F7): không bao giờ dùng skeleton cho lượt tải lại; chỉ hiện khi
// request kéo dài > 500 ms và giữ ≥ 200 ms (useDelayedFlag). Lượt poll bình thường nhanh → không hiện gì.
import { LoaderCircleIcon } from "lucide-react";

import { useDelayedFlag } from "@/lib/use-delayed-flag";
import { cn } from "@/lib/utils";

export function RefreshIndicator({ fetching, className }: { fetching: boolean; className?: string }) {
  const visible = useDelayedFlag(fetching);
  return (
    <span role="status" aria-live="polite" className={cn("inline-flex items-center gap-1", !visible && "sr-only", className)}>
      {visible ? (
        <>
          <LoaderCircleIcon className="size-3.5 motion-safe:animate-spin" aria-hidden />
          Đang cập nhật…
        </>
      ) : null}
    </span>
  );
}
