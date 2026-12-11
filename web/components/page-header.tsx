// Tiêu đề trang dùng chung: tiêu đề, mô tả, cụm thao tác bên phải.
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Hover của nút viền (outline) ở cụm thao tác đầu trang: nền xanh nhạt + chữ / icon xanh, giống icon trên top bar
 * (sidebar-accent, đổi theo bảng màu xanh / đen / cam và chế độ tối). Dùng chung cho header trang chi tiết incident.
 */
export const HEADER_ACTION_HOVER =
  "[&_[data-slot=button][data-variant=outline]:hover]:border-sidebar-accent-foreground/20 [&_[data-slot=button][data-variant=outline]:hover]:bg-sidebar-accent [&_[data-slot=button][data-variant=outline]:hover]:text-sidebar-accent-foreground";

export function PageHeader({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-3", className)}>
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
        {description ? <p className="mt-(--title-gap) text-sm text-muted-foreground">{description}</p> : null}
      </div>
      {actions ? <div className={cn("flex flex-wrap items-center gap-2", HEADER_ACTION_HOVER)}>{actions}</div> : null}
    </div>
  );
}
