"use client";

// Hook của trang Phê duyệt (G5-41): cùng cách làm mới với danh sách incident (use-incidents.ts) — mọi sự kiện WebSocket
// (proposal.updated, incident.*; cả hết hạn do luồng quét nền của backend) tải lại ngay, polling dự phòng khi WS rớt,
// dừng khi Pause. Mỗi lượt chỉ 2 request (GET /proposals + GET /incidents).
import { useCallback, useEffect, useRef, useState } from "react";

import { toApiError } from "@/app/incidents/[id]/detail-api";
import { useLoginRedirect } from "@/app/incidents/[id]/hooks";
import type { ApiError } from "@/lib/api";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import { useIncidentEvents } from "@/lib/use-incident-events";

import { loadApprovals, type ApprovalData } from "./approvals-api";

export const APPROVALS_POLL_MS = 10000;

export function useApprovals() {
  const pollMs = usePollInterval(APPROVALS_POLL_MS);
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<ApprovalData | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
  const again = useRef(false); // sự kiện tới khi đang tải: tải thêm đúng một lượt sau đó
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(
    async (queue = false): Promise<void> => {
      if (inFlight.current) {
        if (queue) again.current = true;
        return;
      }
      inFlight.current = true;
      setFetching(true);
      try {
        do {
          again.current = false;
          try {
            const next = await loadApprovals();
            if (!mounted.current) return;
            setData(next);
            setError(null);
            setUpdatedAt(new Date());
          } catch (e) {
            if (!mounted.current) return;
            const err = toApiError(e);
            if (err.status === 401) toLogin();
            setError(err);
          }
        } while (again.current && mounted.current);
      } finally {
        inFlight.current = false;
        if (mounted.current) {
          setLoading(false);
          setFetching(false);
        }
      }
    },
    [toLogin],
  );

  usePolling(useCallback(() => void load(), [load]), pollMs);
  useIncidentEvents(useCallback(() => void load(true), [load]));

  const refresh = useCallback(() => void load(), [load]);
  return { data, error, loading, fetching, updatedAt, pollMs, refresh };
}
