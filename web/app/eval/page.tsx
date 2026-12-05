import type { Metadata } from "next";

import { EvalView } from "./eval-view";

export const metadata: Metadata = { title: "Đánh giá · ITOPS-03" };

export default function EvalPage() {
  return <EvalView />;
}
