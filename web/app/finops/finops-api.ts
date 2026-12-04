// Gọi API cho trang FinOps (G5-10): GET /finops/summary (src/api/finops.py), chỉ đọc, SRE và Team Lead.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc mock sinh từ model backend (web/lib/mocks/finops.summary.json).
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { FinOpsSummary } from "@/lib/types";

import { mockSummary, type RangeDays } from "./display";

export async function getFinOpsSummary(days: RangeDays): Promise<FinOpsSummary> {
  if (USE_MOCKS) return mockSummary(mocks.finops, days);
  return api<FinOpsSummary>(`/finops/summary?days=${days}`);
}
