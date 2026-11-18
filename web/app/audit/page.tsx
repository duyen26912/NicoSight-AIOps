import type { Metadata } from "next";
import { Suspense } from "react";

import { AuditView } from "./audit-view";

export const metadata: Metadata = { title: "Audit log · ITOPS-03" };

export default function AuditPage() {
  // useSearchParams (bộ lọc trên URL) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense>
      <AuditView />
    </Suspense>
  );
}
