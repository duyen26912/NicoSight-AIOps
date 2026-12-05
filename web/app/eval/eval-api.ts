// Gọi API cho trang Đánh giá (G5-45): GET /eval/summary (src/api/evaluation.py), chỉ đọc, SRE và Team Lead.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc mock sinh từ chính eval/results/dashboard.json (web/lib/mocks/eval.summary.json).
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { EvalSummary } from "@/lib/types";

export async function getEvalSummary(): Promise<EvalSummary> {
  if (USE_MOCKS) return mocks.evaluation;
  return api<EvalSummary>("/eval/summary");
}
