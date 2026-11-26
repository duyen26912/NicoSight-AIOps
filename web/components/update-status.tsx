"use client";

// Dòng trạng thái dưới tiêu đề trang, KHÔNG dùng dấu "·" để ngăn: mỗi cụm thông tin là một nhóm icon + chữ, các cụm
// cách nhau bằng khoảng trắng (16px); icon cho biết cụm đó nói về gì.
//   [📅 24 giờ qua]   [● Dữ liệu mẫu, đã tạm dừng]   [🕒 Cập nhật 18:23:49]
// Dùng chung: Tổng quan, Incidents, Audit, Chaos, header Chi tiết incident.
import { ClockIcon, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { formatClock } from "@/components/incident-display";
import { LiveDot } from "@/components/live-toggle";
import { RefreshIndicator } from "@/components/states/refresh-indicator";
import { useUpdateModeLabel } from "@/lib/live-updates";
import { cn } from "@/lib/utils";

/** Hàng các cụm thông tin, cách nhau 16px, tự xuống dòng khi hẹp. */
export function MetaLine({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("inline-flex flex-wrap items-center gap-x-4 gap-y-1", className)}>{children}</span>;
}

/** Một cụm: icon 14px (màu chữ phụ) + chữ, cách 6px, không xuống dòng giữa cụm. */
export function MetaItem({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Icon className="size-3.5 shrink-0" aria-hidden />
      {children}
    </span>
  );
}

/** Chế độ cập nhật (chấm trạng thái + mô tả) · giờ cập nhật · chỉ báo đang tải. Trả về các cụm để đặt trong MetaLine. */
export function UpdateStatus({
  pollMs,
  realtime = true,
  updatedAt,
  fetching,
}: {
  pollMs: number | null;
  realtime?: boolean;
  updatedAt: Date | null;
  fetching: boolean;
}) {
  const mode = useUpdateModeLabel(pollMs, { realtime });
  return (
    <>
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
        <LiveDot />
        {mode}
      </span>
      {updatedAt ? <MetaItem icon={ClockIcon}>Cập nhật {formatClock(updatedAt)}</MetaItem> : null}
      <RefreshIndicator fetching={fetching} />
    </>
  );
}
