"use client";

// Tự cập nhật dùng chung (spec §8, D5 — điều chỉnh theo WebSocket G3-20 đã có trên develop):
// - Realtime là chính: WS /api/v1/ws báo thay đổi → hook tải lại REST ngay (lib/use-incident-events.ts).
// - Polling là dự phòng: khi WS đang kết nối, chu kỳ giãn ra FALLBACK_POLL_MS (30 s); mất WS / chế độ mock → chu kỳ
//   theo tầng của từng màn (danh sách 5 s, chi tiết 3 s khi đang chạy / 15 s khi yên, audit 15 s).
// - Live / Pause (nút ở top bar): Pause = KHÔNG gửi request định kỳ nào và bỏ qua sự kiện WS; nút "Làm mới" vẫn dùng
//   được. Bật lại → tải ngay một lượt. Lựa chọn lưu trong localStorage của trình duyệt.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import { USE_MOCKS } from "@/lib/auth";
import { incidentStream } from "@/lib/realtime";

/** Chu kỳ dự phòng khi WebSocket đang kết nối. */
export const FALLBACK_POLL_MS = 30_000;

const STORAGE_KEY = "nicosight.live";

interface LiveUpdates {
  live: boolean;
  setLive: (live: boolean) => void;
}

const LiveContext = createContext<LiveUpdates>({ live: true, setLive: () => undefined });

export function LiveUpdatesProvider({ children }: { children: ReactNode }) {
  const [live, setLiveState] = useState(true);

  // Đọc lựa chọn đã lưu sau khi mount (server không có localStorage) — callback hẹn giờ để không setState trong effect.
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        if (window.localStorage.getItem(STORAGE_KEY) === "0") setLiveState(false);
      } catch {
        // localStorage bị chặn: mặc định Live
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);

  const setLive = useCallback((value: boolean) => {
    setLiveState(value);
    try {
      window.localStorage.setItem(STORAGE_KEY, value ? "1" : "0");
    } catch {
      // bỏ qua
    }
  }, []);

  const value = useMemo(() => ({ live, setLive }), [live, setLive]);
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

export function useLiveUpdates(): LiveUpdates {
  return useContext(LiveContext);
}

/** WebSocket đang kết nối (luôn false ở chế độ mock). */
export function useRealtimeConnected(): boolean {
  const connected = useSyncExternalStore(
    incidentStream.onStatus,
    () => incidentStream.connected,
    () => false,
  );
  return !USE_MOCKS && connected;
}

/**
 * Chu kỳ poll thực tế của một màn: null = đang Pause (không poll). `realtime: false` cho dữ liệu WS không báo
 * (audit, chaos) — giữ nguyên chu kỳ gốc.
 */
export function usePollInterval(baseMs: number, { realtime = true }: { realtime?: boolean } = {}): number | null {
  const { live } = useLiveUpdates();
  const connected = useRealtimeConnected();
  if (!live) return null;
  return realtime && connected ? Math.max(baseMs, FALLBACK_POLL_MS) : baseMs;
}

/** Dòng mô tả cách trang đang tự cập nhật, cho PageHeader / header chi tiết. */
export function useUpdateModeLabel(pollMs: number | null, { realtime = true }: { realtime?: boolean } = {}): string {
  const connected = useRealtimeConnected();
  // Mock: chấm trạng thái (xám khi Pause) đã cho biết đang tạm dừng → không lặp lại bằng chữ.
  if (USE_MOCKS) return "Dữ liệu mẫu (mock)";
  if (pollMs === null) return "Đã tạm dừng cập nhật";
  if (realtime && connected) return `Realtime, dự phòng mỗi ${pollMs / 1000} giây`;
  return `Tự làm mới mỗi ${pollMs / 1000} giây`;
}

/**
 * Vòng poll dùng chung cho các hook dữ liệu. Tab ẩn thì ngừng, hiện lại thì tải ngay. Tải ngay khi: lần đầu (kể cả đang
 * Pause, để trang có dữ liệu), đổi nguồn (`load` mới, vd. sang incident khác), hoặc vừa bật lại từ Pause. Chỉ đổi chu kỳ
 * (WS nối / mất) thì không bắn thêm request. Lần tải chạy trong callback hẹn giờ (react-hooks/set-state-in-effect).
 */
export function usePolling(load: () => void, pollMs: number | null) {
  const lastLoad = useRef<(() => void) | null>(null);
  const lastPoll = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    const immediate = lastLoad.current !== load || (lastPoll.current === null && pollMs !== null);
    lastPoll.current = pollMs;
    // Ghi nhận `load` chỉ khi lượt tải thật sự chạy: StrictMode (dev) chạy effect 2 lần và huỷ hẹn giờ của lần đầu.
    const run = () => {
      lastLoad.current = load;
      load();
    };
    const first = immediate ? setTimeout(run, 0) : null;
    if (pollMs === null) {
      return () => {
        if (first) clearTimeout(first);
      };
    }
    const tick = () => {
      if (document.visibilityState === "visible") run();
    };
    const timer = setInterval(tick, pollMs);
    document.addEventListener("visibilitychange", tick);
    return () => {
      if (first) clearTimeout(first);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [load, pollMs]);
}
