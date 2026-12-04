import type { Metadata } from "next";

import { Dashboard } from "../_dashboard/dashboard";

export const metadata: Metadata = { title: "Tổng quan · ITOPS-03" };

export default function OverviewPage() {
  return <Dashboard />;
}
