"use client";

// Hook của màn chi tiết incident (MVP-12): poll GET /incidents/{id} và đồng hồ cho đếm ngược hạn duyệt.
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { LOGIN_PATH } from "@/lib/auth";
import type { IncidentDetail } from "@/lib/types";
import { useIncidentEvents } from "@/lib/use-incident-events";

import { getIncident, toApiError } from "./detail-api";

/** Poll dày để thấy executing → executed / failed sớm (MVP-11/12: 3 giây). G3-20: WebSocket báo thay đổi của
 *  incident này thì tải lại ngay; polling giữ làm dự phòng khi mất socket. */
export const DETAIL_POLL_MS = 3000;

/** Cookie hết hạn giữa phiên (API trả 401) → về /login, nhớ trang đang mở. */
export function useLoginRedirect(): () => void {
  const router = useRouter();
  return useCallback(() => {
    const here = `${window.location.pathname}${window.location.search}`;
    router.replace(`${LOGIN_PATH}?next=${encodeURIComponent(here)}`);
  }, [router]);
}

export interface IncidentDetailState {
  data: IncidentDetail | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ để màn hình không trống khi backend chập chờn. */
  error: ApiError | null;
  loading: boolean;
  updatedAt: Date | null;
  refresh: () => void;
  /** Thay dữ liệu ngay (vd. bằng Proposal backend trả sau thao tác) mà không chờ lượt poll kế. */
  mutate: (update: (prev: IncidentDetail | null) => IncidentDetail | null) => void;
}

export function useIncidentDetail(id: string, intervalMs = DETAIL_POLL_MS): IncidentDetailState {
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<IncidentDetail | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
  const again = useRef(false); // sự kiện tới khi đang GET: tải thêm đúng một lượt sau đó
  const current = useRef(id); // chuyển sang incident khác: bỏ kết quả của incident cũ

  useEffect(() => {
    current.current = id;
    return () => {
      current.current = "";
    };
  }, [id]);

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
          const detail = await getIncident(id);
          if (current.current !== id) return;
          setData(detail);
          setError(null);
          setUpdatedAt(new Date());
        } catch (e) {
          if (current.current !== id) return;
          const err = toApiError(e);
          if (err.status === 401) toLogin();
          setError(err);
        }
      } while (again.current && current.current === id);
    } finally {
      inFlight.current = false;
      if (current.current === id) setLoading(false);
    }
  }, [id, toLogin]);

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
  useIncidentEvents(onEvent, id);
  const mutate = useCallback(
    (update: (prev: IncidentDetail | null) => IncidentDetail | null) => setData(update),
    [],
  );
  return { data, error, loading, updatedAt, refresh, mutate };
}

/** Thời điểm hiện tại (ms), cập nhật mỗi `intervalMs` — cho đồng hồ đếm ngược. */
export function useNow(intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(timer);
  }, [intervalMs]);
  return now;
}
