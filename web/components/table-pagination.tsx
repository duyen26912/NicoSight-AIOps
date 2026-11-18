"use client";

// Phân trang ở client cho bảng (MVP-11 danh sách incident, MVP-16 audit log): trái "Hiển thị a–b trong N",
// phải ‹ Trang x / y ›. Đổi `resetKey` (vd. bộ lọc) → về trang 1, đặt lại lúc render, không qua effect.
// Dùng chung: Incidents, Audit, Chaos, 2 khối danh sách ở Tổng quan.
import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function usePagination<T>(rows: T[], pageSize: number, resetKey: string) {
  const [state, setState] = useState({ key: resetKey, page: 1 });
  if (state.key !== resetKey) setState({ key: resetKey, page: 1 });
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
  const page = Math.min(state.page, pageCount); // dữ liệu poll về ít đi thì không đứng ở trang rỗng
  const start = (page - 1) * pageSize;
  const pageRows = rows.slice(start, start + pageSize);
  const goTo = (p: number) => setState({ key: resetKey, page: Math.min(Math.max(p, 1), pageCount) });
  return { page, pageCount, pageRows, start, total: rows.length, goTo };
}

export function TablePagination({
  page,
  pageCount,
  start,
  shown,
  total,
  unit,
  goTo,
  className,
  children,
}: {
  page: number;
  pageCount: number;
  start: number;
  shown: number;
  total: number;
  /** Đơn vị đếm, vd. "incident", "bản ghi". */
  unit: string;
  goTo: (page: number) => void;
  /** Ghi đè lề, vd. khớp lề card nhỏ hơn. */
  className?: string;
  /** Thông tin thêm cạnh dòng đếm (vd. trạng thái khoá ở Chaos). */
  children?: ReactNode;
}) {
  return (
    <div className={cn("flex flex-wrap items-center justify-between gap-3 border-t px-4 py-4 text-sm text-muted-foreground md:px-6", className)}>
      <span className="tabular-nums">
        Hiển thị {start + 1}–{start + shown} trong {total} {unit}
        {children}
      </span>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="icon-sm" onClick={() => goTo(page - 1)} disabled={page <= 1} aria-label="Trang trước">
          <ChevronLeftIcon />
        </Button>
        <span className="tabular-nums">
          Trang {page} / {pageCount}
        </span>
        <Button variant="outline" size="icon-sm" onClick={() => goTo(page + 1)} disabled={page >= pageCount} aria-label="Trang sau">
          <ChevronRightIcon />
        </Button>
      </div>
    </div>
  );
}
