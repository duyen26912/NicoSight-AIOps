"use client";

// Hook của màn Audit log (MVP-16): poll GET /audit, cùng cách làm với danh sách incident (MVP-11).
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import type { AuditLog } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";
import { useLoginRedirect } from "../incidents/[id]/hooks";
import { AUDIT_LIMIT, AUDIT_PAGE, getAuditLog } from "./audit-api";

/** Audit chỉ đọc, WebSocket không báo audit → poll 15 s (spec §8), dừng khi Pause. */
export const AUDIT_POLL_MS = 15_000;

export interface AuditState {
  data: AuditLog | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ để bảng không trống khi backend chập chờn. */
  error: ApiError | null;
  loading: boolean;
  /** Đang có request (kể cả lượt poll) — cho chỉ báo "đang cập nhật" có trễ (spec F7). */
  fetching: boolean;
  updatedAt: Date | null;
  /** Chu kỳ poll đang dùng; null = Pause. */
  pollMs: number | null;
  /** Số bản ghi đang xin backend (200 → tối đa 1000). */
  limit: number;
  /** Xin thêm 200 bản ghi cũ hơn (tới AUDIT_LIMIT); null khi đã tới trần. */
  loadOlder: (() => void) | null;
  refresh: () => void;
}

export function useAuditLog(): AuditState {
  const pollMs = usePollInterval(AUDIT_POLL_MS, { realtime: false });
  const [limit, setLimit] = useState(AUDIT_PAGE);
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<AuditLog | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // limit đọc qua ref: bấm "Tải bản ghi cũ hơn" lúc đang có request thì xếp thêm đúng một lượt (không bị bỏ qua).
  const limitRef = useRef(limit);
  const again = useRef(false);

  const load = useCallback(async (queue = false): Promise<void> => {
    if (inFlight.current) {
      if (queue) again.current = true;
      return; // backend chậm hơn chu kỳ poll: bỏ lượt, không chồng request
    }
    inFlight.current = true;
    setFetching(true);
    try {
      do {
        again.current = false;
        try {
          const log = await getAuditLog(limitRef.current);
          if (!mounted.current) return;
          setData(log);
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
  }, [toLogin]);

  usePolling(useCallback(() => void load(), [load]), pollMs);

  const refresh = useCallback(() => void load(), [load]);
  const loadOlder =
    limit < AUDIT_LIMIT
      ? () => {
          const next = Math.min(limitRef.current + AUDIT_PAGE, AUDIT_LIMIT);
          limitRef.current = next;
          setLimit(next);
          void load(true);
        }
      : null;
  return { data, error, loading, fetching, updatedAt, pollMs, limit, loadOlder, refresh };
}
