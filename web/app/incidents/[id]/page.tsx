import type { Metadata } from "next";
import { Suspense } from "react";

import { DetailPageSkeleton } from "@/components/states/page-skeleton";

import { IncidentDetailView } from "./incident-detail";

export async function generateMetadata({ params }: PageProps<"/incidents/[id]">): Promise<Metadata> {
  const { id } = await params;
  return { title: `Incident ${id} · ITOPS-03` };
}

export default async function IncidentDetailPage({ params }: PageProps<"/incidents/[id]">) {
  const { id } = await params;
  // useSearchParams (chế độ xem + tab trên URL, G5-33) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense fallback={<main className="flex flex-1 flex-col gap-6 p-4 md:p-6 lg:p-8"><DetailPageSkeleton /></main>}>
      <IncidentDetailView id={id} />
    </Suspense>
  );
}
