import type { Metadata } from "next";
import { Suspense } from "react";

import { IncidentList } from "./incident-list";

export const metadata: Metadata = { title: "Incidents · ITOPS-03" };

export default function IncidentListPage() {
  // useSearchParams (bộ lọc ?status=) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense>
      <IncidentList />
    </Suspense>
  );
}
