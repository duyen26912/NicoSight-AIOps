import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/states/page-skeleton";

import { ApprovalList } from "./approval-list";

export const metadata: Metadata = { title: "Phê duyệt · ITOPS-03" };

export default function ApprovalsPage() {
  // useSearchParams (tab, bộ lọc trên URL) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense fallback={<ListPageSkeleton label="Đang tải danh sách đề xuất" />}>
      <ApprovalList />
    </Suspense>
  );
}
