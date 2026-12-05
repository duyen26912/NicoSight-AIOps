"use client";

// Hook của trang Đánh giá (G5-45): tải GET /eval/summary, poll chậm vì số chỉ đổi khi deploy bản có kết quả bench mới.
import { useCallback, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import type { EvalSummary } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";
import { useLoginRedirect } from "../incidents/[id]/hooks";
import { getEvalSummary } from "./eval-api";

/** Số đánh giá nằm trong image backend, chỉ đổi khi deploy → poll 5 phút, dừng khi Pause. */
export const EVAL_POLL_MS = 300_000;

export function useEvalSummary() {
  const pollMs = usePollInterval(EVAL_POLL_MS, { realtime: false });
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<EvalSummary | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [fetching, setFetching] = useState(false);
  const latest = useRef(0);

  const load = useCallback(async () => {
    const seq = ++latest.current;
    setFetching(true);
    try {
      const next = await getEvalSummary();
      if (seq !== latest.current) return;
      setData(next);
      setUpdatedAt(new Date());
      setError(null);
    } catch (e) {
      if (seq !== latest.current) return;
      const err = toApiError(e);
      if (err.status === 401) toLogin();
      setError(err);
    } finally {
      if (seq === latest.current) setFetching(false);
    }
  }, [toLogin]);

  const refresh = useCallback(() => void load(), [load]);
  usePolling(refresh, pollMs);

  return { data, updatedAt, error, loading: !data && !error, fetching, pollMs, refresh };
}
