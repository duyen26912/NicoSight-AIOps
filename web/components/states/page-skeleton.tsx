// Skeleton theo hình trang (spec F7): chỉ dùng cho LẦN TẢI ĐẦU (kể cả fallback của <Suspense> khi trang
// dùng useSearchParams). Lượt tải lại không bao giờ hiện skeleton — xem RefreshIndicator.
import type { ReactNode } from "react";

import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/** Khung <main> giống các trang danh sách (padding / khoảng cách). */
const LIST_PAGE = "flex-1 space-y-6 p-4 md:p-6 lg:p-8";

function HeaderSkeleton() {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="space-y-2">
        <Skeleton className="h-8 w-64 max-w-full" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <Skeleton className="h-9 w-28" />
    </div>
  );
}

/** Trang danh sách: tiêu đề · (KPI) · thẻ chứa tìm kiếm + bộ lọc + bảng. Dùng cho Incidents, Audit, Chaos. */
export function ListPageSkeleton({
  label,
  kpis = 4,
  banner = false,
  rows = 6,
  className,
}: {
  /** Nhãn cho trình đọc màn hình, vd. "Đang tải danh sách incident". */
  label: string;
  kpis?: number;
  /** Dải thông báo phía trên bảng (vd. trạng thái hash chain của Audit). */
  banner?: boolean;
  rows?: number;
  className?: string;
}) {
  return (
    <main className={cn(LIST_PAGE, className)} aria-busy="true" aria-label={label}>
      <HeaderSkeleton />
      {kpis > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
          {Array.from({ length: kpis }, (_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : null}
      {banner ? <Skeleton className="h-11 rounded-lg" /> : null}
      <Card className="gap-0 py-0">
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6">
          <div className="space-y-2">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-4 w-72 max-w-full" />
          </div>
          <Skeleton className="h-9 w-full sm:w-80" />
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3 border-b py-4 md:px-6">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-9 w-40" />
          ))}
        </CardContent>
        <CardContent className="space-y-3 py-4 md:px-6">
          {Array.from({ length: rows }, (_, i) => (
            <Skeleton key={i} className="h-9 w-full" />
          ))}
        </CardContent>
      </Card>
    </main>
  );
}

/** Trang chi tiết incident: tiêu đề · 4 KPI chẩn đoán · Tabs | (Đề xuất · Thông tin incident). `back` = nút quay lại thật. */
export function DetailPageSkeleton({ back, className }: { back?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex min-h-0 flex-1 flex-col gap-6", className)} aria-busy="true" aria-label="Đang tải incident">
      <div className="flex items-center gap-3">
        {back ?? <Skeleton className="size-9 shrink-0" />}
        <div className="space-y-2">
          <Skeleton className="h-7 w-80 max-w-full" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-30 rounded-xl" />
        ))}
      </div>
      {/* Cùng lưới với trang thật (incident-detail.tsx): desktop Tabs trái | Đề xuất + Thông tin incident phải. */}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_26rem]">
        <Skeleton className="h-120 rounded-xl" />
        <div className="grid gap-6">
          <Skeleton className="h-72 rounded-xl" />
          <Skeleton className="h-48 rounded-xl" />
        </div>
      </div>
    </div>
  );
}
