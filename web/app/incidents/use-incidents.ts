"use client";

// Hook của màn danh sách incident (MVP-11). G3-20: WebSocket /api/v1/ws có sự kiện là tải lại ngay; polling dự phòng
// (5 s khi không có WS, 30 s khi có — lib/live-updates.tsx), dừng hẳn khi người dùng bấm Pause.
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import type { IncidentListItem } from "@/lib/types";
import { useIncidentEvents } from "@/lib/use-incident-events";

import { toApiError } from "./[id]/detail-api";
import { useLoginRedirect } from "./[id]/hooks";
import { listIncidents } from "./list-api";

/** Chu kỳ khi không có realtime (spec §8: 5 s); có WebSocket thì giãn ra 30 s (lib/live-updates.tsx). */
export const LIST_POLL_MS = 5000;

export interface IncidentListState {
  data: IncidentListItem[] | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ để bảng không trống khi backend chập chờn. */
  error: ApiError | null;
  loading: boolean;
  /** Đang có request (kể cả lượt poll) — cho chỉ báo "đang cập nhật" có trễ (spec F7). */
  fetching: boolean;
  updatedAt: Date | null;
  /** Chu kỳ poll đang dùng; null = Pause. */
  pollMs: number | null;
  refresh: () => void;
}

export function useIncidents(baseMs = LIST_POLL_MS): IncidentListState {
  const pollMs = usePollInterval(baseMs);
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<IncidentListItem[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
  const again = useRef(false); // sự kiện tới khi đang GET: tải thêm đúng một lượt sau đó
  // Rời trang khi request còn chạy: bỏ kết quả, và không chuyển về /login từ trang khác nếu request đó trả 401.
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(async (queue = false): Promise<void> => {
    if (inFlight.current) {
      if (queue) again.current = true; // sự kiện realtime: không bỏ, xếp một lượt sau GET đang chạy
      return; // backend chậm hơn chu kỳ poll: bỏ lượt, không chồng request
    }
    inFlight.current = true;
    setFetching(true);
    try {
      do {
        again.current = false;
        try {
          const list = await listIncidents();
          if (!mounted.current) return;
          setData(list);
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
  const onEvent = useCallback(() => void load(true), [load]);
  useIncidentEvents(onEvent);
  return { data, error, loading, fetching, updatedAt, pollMs, refresh };
}
