"use client";

// Hook của trang FinOps (G5-10): poll GET /finops/summary theo khoảng đang chọn, cùng cách làm với Audit log.
import { useCallback, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import type { FinOpsSummary } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";
import { useLoginRedirect } from "../incidents/[id]/hooks";
import type { RangeDays } from "./display";
import { getFinOpsSummary } from "./finops-api";

/** Số chi phí đổi chậm, WebSocket không báo → poll 60 s, dừng khi Pause. */
export const FINOPS_POLL_MS = 60_000;

export function useFinOps(days: RangeDays) {
  const pollMs = usePollInterval(FINOPS_POLL_MS, { realtime: false });
  const toLogin = useLoginRedirect();
  const [result, setResult] = useState<{ days: RangeDays; data: FinOpsSummary; at: Date } | null>(null);
  const [failure, setFailure] = useState<{ days: RangeDays; error: ApiError } | null>(null);
  const [fetching, setFetching] = useState(false);
  // Chỉ nhận kết quả của lượt tải mới nhất: đổi khoảng lúc request cũ chưa về không bị ghi đè ngược.
  const latest = useRef(0);

  const load = useCallback(async () => {
    const seq = ++latest.current;
    setFetching(true);
    try {
      const data = await getFinOpsSummary(days);
      if (seq !== latest.current) return;
      setResult({ days, data, at: new Date() });
      setFailure(null);
    } catch (e) {
      if (seq !== latest.current) return;
      const error = toApiError(e);
      if (error.status === 401) toLogin();
      setFailure({ days, error });
    } finally {
      if (seq === latest.current) setFetching(false);
    }
  }, [days, toLogin]);

  const refresh = useCallback(() => void load(), [load]);
  usePolling(refresh, pollMs);

  // Số của khoảng khác không được hiện dưới nhãn khoảng đang chọn.
  const current = result?.days === days ? result : null;
  const error = failure?.days === days ? failure.error : null;
  return {
    data: current?.data ?? null,
    updatedAt: current?.at ?? null,
    error,
    loading: !current && !error,
    fetching,
    pollMs,
    refresh,
  };
}
