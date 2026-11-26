import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/states/page-skeleton";

import { IncidentList } from "./incident-list";

export const metadata: Metadata = { title: "Incidents · ITOPS-03" };

export default function IncidentListPage() {
  // useSearchParams (bộ lọc ?status=) cần Suspense để `next build` không lỗi khi prerender.
  // Fallback = skeleton theo hình trang: trước đây không có fallback nên trang trống cho tới khi hydrate (spec F7).
  return (
    <Suspense fallback={<ListPageSkeleton label="Đang tải danh sách incident" />}>
      <IncidentList />
    </Suspense>
  );
}
