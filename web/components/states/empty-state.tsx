// Trạng thái rỗng dùng chung (spec F7): icon + một câu + thao tác sửa chính (xoá bộ lọc, đổi khoảng thời gian…).
// Thay cho các bản sao cục bộ trước đây (Empty ở Tổng quan, EmptyState ở chi tiết incident) — giữ nguyên giao diện.
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { TableCell, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

export function EmptyState({
  icon: Icon,
  children,
  action,
  className,
}: {
  icon: LucideIcon;
  /** Một câu mô tả vì sao trống. */
  children: ReactNode;
  /** Thao tác sửa chính, vd. <Button>Xoá bộ lọc</Button>. Bỏ trống khi không có gì để sửa. */
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 py-10 text-center text-sm whitespace-normal text-muted-foreground", className)}>
      <Icon className="size-6 text-muted-foreground/70" aria-hidden />
      <p>{children}</p>
      {action ? <div className="mt-1">{action}</div> : null}
    </div>
  );
}

/** EmptyState nằm trong bảng shadcn: một dòng trải hết số cột. */
export function EmptyTableRow({ colSpan, ...props }: { colSpan: number } & Parameters<typeof EmptyState>[0]) {
  return (
    <TableRow className="hover:bg-transparent">
      <TableCell colSpan={colSpan} className="p-0">
        <EmptyState {...props} />
      </TableCell>
    </TableRow>
  );
}
