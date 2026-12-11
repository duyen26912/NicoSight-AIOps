import type { Metadata } from "next";
import { Suspense } from "react";

import { DocsView } from "./docs-view";

export const metadata: Metadata = { title: "Tài liệu · ITOPS-03" };

export default function DocsPage() {
  // useSearchParams (chương trên URL) cần Suspense để `next build` không lỗi khi prerender.
  return (
    <Suspense fallback={null}>
      <DocsView />
    </Suspense>
  );
}
