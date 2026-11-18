"use client";

// Hook của màn Audit log (MVP-16): poll GET /audit, cùng cách làm với danh sách incident (MVP-11).
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import type { AuditLog } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";
import { useLoginRedirect } from "../incidents/[id]/hooks";
import { getAuditLog } from "./audit-api";

/** Audit chỉ đọc, không cần dày như màn incident; 5 giây đủ thấy thao tác vừa làm ở tab khác. */
export const AUDIT_POLL_MS = 5000;

export interface AuditState {
  data: AuditLog | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ để bảng không trống khi backend chập chờn. */
  error: ApiError | null;
  loading: boolean;
  updatedAt: Date | null;
  refresh: () => void;
}

export function useAuditLog(intervalMs = AUDIT_POLL_MS): AuditState {
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<AuditLog | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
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
      const log = await getAuditLog();
      if (!mounted.current) return;
      setData(log);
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
    // Tab ẩn thì ngừng poll, hiện lại thì tải ngay; lần tải đầu chạy trong callback hẹn giờ (react-hooks/set-state-in-effect).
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
