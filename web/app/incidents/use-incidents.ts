"use client";

// Hook của màn danh sách incident (MVP-11): poll GET /incidents mỗi 3 giây. WebSocket để sau MVP (US03).
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import type { Incident } from "@/lib/types";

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
  // Rời trang khi request còn chạy: bỏ kết quả, và không chuyển về /login từ trang khác nếu request đó trả 401.
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(async () => {
    if (inFlight.current) return; // backend chậm hơn chu kỳ poll: bỏ lượt, không chồng request
    inFlight.current = true;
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
  return { data, error, loading, updatedAt, refresh };
}
