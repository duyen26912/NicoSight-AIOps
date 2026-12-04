import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/states/page-skeleton";

import { FinOpsView } from "./finops-view";

export const metadata: Metadata = { title: "Chi phí LLM · ITOPS-03" };

export default function FinOpsPage() {
  // useSearchParams (khoảng thời gian trên URL) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense fallback={<ListPageSkeleton label="Đang tải chi phí LLM" />}>
      <FinOpsView />
    </Suspense>
  );
}
