import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/states/page-skeleton";

import { AuditView } from "./audit-view";

export const metadata: Metadata = { title: "Nhật ký audit · ITOPS-03" };

export default function AuditPage() {
  // useSearchParams (bộ lọc trên URL) cần Suspense để `next build` không lỗi khi prerender.
  // Fallback = skeleton theo hình trang (spec F7) thay vì trang trống tới khi hydrate.
  return (
    <Suspense fallback={<ListPageSkeleton label="Đang tải nhật ký audit" kpis={0} banner />}>
      <AuditView />
    </Suspense>
  );
}
