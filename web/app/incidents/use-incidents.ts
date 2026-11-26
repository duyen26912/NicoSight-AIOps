"use client";

// Hook của màn danh sách incident (MVP-11): poll GET /incidents mỗi 3 giây. G3-20: thêm WebSocket /api/v1/ws,
// có sự kiện là tải lại ngay; polling vẫn chạy để dự phòng khi mất socket.
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import type { Incident } from "@/lib/types";
import { useIncidentEvents } from "@/lib/use-incident-events";

import { toApiError } from "./[id]/detail-api";
import { useLoginRedirect } from "./[id]/hooks";
import { listIncidents } from "./list-api";

export const LIST_POLL_MS = 3000;

export interface IncidentListState {
  data: Incident[] | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ để bảng không trống khi backend chập chờn. */
  error: ApiError | null;
  loading: boolean;
  updatedAt: Date | null;
  refresh: () => void;
}

export function useIncidents(intervalMs = LIST_POLL_MS): IncidentListState {
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<Incident[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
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
      if (mounted.current) setLoading(false);
    }
  }, [toLogin]);

  useEffect(() => {
    // Tab ẩn thì ngừng poll, hiện lại thì tải ngay. Lần tải đầu chạy trong callback hẹn giờ
    // (không gọi thẳng trong thân effect — luật react-hooks/set-state-in-effect).
    const tick = () => {
      if (document.visibilityState === "visible") void load();
    };
    const first = setTimeout(() => void load(), 0);
    const timer = setInterval(tick, intervalMs);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [load, intervalMs]);

  const refresh = useCallback(() => void load(), [load]);
  const onEvent = useCallback(() => void load(true), [load]);
  useIncidentEvents(onEvent);
  return { data, error, loading, updatedAt, refresh };
}
