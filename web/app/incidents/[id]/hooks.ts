"use client";

// Hook của màn chi tiết incident (MVP-12): GET /incidents/{id} theo realtime + poll dự phòng, và đồng hồ cho đếm ngược.
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { LOGIN_PATH } from "@/lib/auth";
import { usePolling, usePollInterval } from "@/lib/live-updates";
import type { AgentTrace, IncidentContext, IncidentDetail } from "@/lib/types";
import { useDiagnosisSteps, useIncidentEvents } from "@/lib/use-incident-events";

import { getIncident, getIncidentContext, getIncidentTrace, toApiError } from "./detail-api";

/** Chu kỳ poll khi KHÔNG có realtime (spec §8): 3 s khi incident đang chẩn đoán / chờ duyệt / thực thi (thấy executing →
 *  executed sớm), 15 s khi yên. G3-20: WebSocket báo thay đổi của incident này thì tải lại ngay và poll giãn ra 30 s. */
export const DETAIL_FAST_POLL_MS = 3000;
export const DETAIL_SLOW_POLL_MS = 15_000;

/** Incident đang có việc chạy: cần thấy thay đổi trạng thái sớm. */
export function isBusyIncident(d: IncidentDetail | null): boolean {
  if (!d) return true;
  return (
    d.status === "new" ||
    d.status === "diagnosing" ||
    d.status === "awaiting_approval" ||
    d.status === "executing" ||
    d.proposals.some((p) => p.status === "pending" || p.status === "executing")
  );
}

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
  /** Đang có request (kể cả lượt poll) — cho chỉ báo "đang cập nhật" có trễ (spec F7). */
  fetching: boolean;
  updatedAt: Date | null;
  /** Chu kỳ poll đang dùng; null = Pause. */
  pollMs: number | null;
  refresh: () => void;
  /** Thay dữ liệu ngay (vd. bằng Proposal backend trả sau thao tác) mà không chờ lượt poll kế. */
  mutate: (update: (prev: IncidentDetail | null) => IncidentDetail | null) => void;
}

export function useIncidentDetail(id: string): IncidentDetailState {
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<IncidentDetail | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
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
    setFetching(true);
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
      if (current.current === id) {
        setLoading(false);
        setFetching(false);
      }
    }
  }, [id, toLogin]);

  const pollMs = usePollInterval(isBusyIncident(data) ? DETAIL_FAST_POLL_MS : DETAIL_SLOW_POLL_MS);
  usePolling(useCallback(() => void load(), [load]), pollMs);

  const refresh = useCallback(() => void load(), [load]);
  const onEvent = useCallback(() => void load(true), [load]);
  useIncidentEvents(onEvent, id);
  const mutate = useCallback(
    (update: (prev: IncidentDetail | null) => IncidentDetail | null) => setData(update),
    [],
  );
  return { data, error, loading, fetching, updatedAt, pollMs, refresh, mutate };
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

export const CONTEXT_POLL_MS = 30_000;

/** GET /incidents/{id}/context (G5-22): bối cảnh cho tab Tổng quan; làm mới 30 s (backend cache 20 s) và khi incident
 *  đổi trạng thái (`version`: chuỗi tóm tắt trạng thái, xem `contextVersion`). Lỗi không chặn trang: tab Tổng quan nói
 *  rõ phần nào thiếu. */
export function useIncidentContext(id: string, version: string) {
  const [data, setData] = useState<IncidentContext | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    try {
      const ctx = await getIncidentContext(id);
      setData(ctx);
      setError(null);
    } catch (e) {
      setError(toApiError(e));
    } finally {
      setLoading(false);
    }
  }, [id]);
  const pollMs = usePollInterval(CONTEXT_POLL_MS, { realtime: false });
  usePolling(useCallback(() => void load(), [load]), pollMs);
  const seen = useRef(version);
  useEffect(() => {
    if (seen.current === version) return; // lần đầu: usePolling đã tải
    seen.current = version;
    const t = setTimeout(() => void load(), 0);
    return () => clearTimeout(t);
  }, [load, version]);
  return { data, error, loading };
}

/** Trạng thái incident đáng tải lại bối cảnh: đổi status, có kết quả chẩn đoán, đề xuất đổi trạng thái. */
export const contextVersion = (d: IncidentDetail | null): string =>
  d ? [d.status, d.rca?.finished_at ?? "", ...d.proposals.map((p) => `${p.id}:${p.status}`)].join("|") : "";

export const TRACE_POLL_MS = 3000;

/** GET /incidents/{id}/trace (G5-31). Tải lại khi: nhận `diagnosis.step` của incident này (gộp, useDiagnosisSteps),
 *  incident đổi trạng thái (`version`), và poll dự phòng khi đang chẩn đoán. `generation` null = lần mới nhất. */
export function useIncidentTrace(incident: IncidentDetail, generation: number | null, version: string) {
  const id = incident.id;
  const key = `${id}:${generation ?? "latest"}`;
  const [state, setState] = useState<{ key: string; data: AgentTrace | null; error: ApiError | null }>({
    key,
    data: null,
    error: null,
  });
  const [loading, setLoading] = useState(true);
  const issued = useRef(0);
  const applied = useRef(0);
  const current = useRef(key);
  useEffect(() => {
    current.current = key;
  }, [key]);

  const load = useCallback(async () => {
    const request = ++issued.current;
    setLoading(true);
    // Câu trả lời về trễ hơn câu trả lời mới hơn, hoặc của lần chẩn đoán không còn xem: bỏ.
    const stale = () => current.current !== key || request < applied.current;
    try {
      const data = await getIncidentTrace(id, generation ?? undefined);
      if (stale()) return;
      applied.current = request;
      setState({ key, data, error: null });
    } catch (e) {
      if (stale()) return;
      applied.current = request;
      setState((prev) => ({ key, data: prev.key === key ? prev.data : null, error: toApiError(e) }));
    } finally {
      if (request === issued.current) setLoading(false);
    }
  }, [id, generation, key]);

  const mine = state.key === key;
  const data = mine ? state.data : null;
  const running = data?.status === "running" || incident.status === "new" || incident.status === "diagnosing";
  const interval = usePollInterval(TRACE_POLL_MS);
  const reload = useCallback(() => void load(), [load]);
  usePolling(reload, running ? interval : null);
  useDiagnosisSteps(reload, id);
  const seen = useRef(version);
  useEffect(() => {
    if (seen.current === version) return; // lần đầu: usePolling đã tải
    seen.current = version;
    const t = setTimeout(reload, 0);
    return () => clearTimeout(t);
  }, [reload, version]);

  return { data, error: mine ? state.error : null, loading: loading || !mine, reload };
}
