import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/states/page-skeleton";

import { MemoryView } from "./memory-view";

export const metadata: Metadata = { title: "Kho tri thức · ITOPS-03" };

export default function MemoryPage() {
  // useSearchParams (tab trên URL) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense fallback={<ListPageSkeleton label="Đang tải kho tri thức" kpis={5} />}>
      <MemoryView />
    </Suspense>
  );
}
