"use client";

// Cờ hiện chỉ báo "đang cập nhật" theo spec F7 (Strato loading pattern): chỉ hiện khi việc bận kéo dài
// ≥ `delayMs` (mặc định 500 ms) và đã hiện thì giữ ≥ `minVisibleMs` (mặc định 200 ms) để không nhấp nháy.
// Lõi hẹn giờ tách thành hàm thuần (createDelayedFlag) để test bằng fake timer, không cần render React.
import { useEffect, useRef, useState } from "react";

export interface DelayedFlagOptions {
  delayMs?: number;
  minVisibleMs?: number;
}

export interface DelayedFlag {
  /** Báo trạng thái bận hiện tại; có thể gọi lặp lại với cùng giá trị. */
  set(active: boolean): void;
  /** Huỷ mọi hẹn giờ (khi unmount). */
  dispose(): void;
}

export const DEFAULT_DELAY_MS = 500;
export const DEFAULT_MIN_VISIBLE_MS = 200;

export function createDelayedFlag(
  onChange: (visible: boolean) => void,
  { delayMs = DEFAULT_DELAY_MS, minVisibleMs = DEFAULT_MIN_VISIBLE_MS }: DelayedFlagOptions = {},
  now: () => number = Date.now,
): DelayedFlag {
  let active = false;
  let visible = false;
  let shownAt = 0;
  let showTimer: ReturnType<typeof setTimeout> | null = null;
  let hideTimer: ReturnType<typeof setTimeout> | null = null;

  const clear = (t: ReturnType<typeof setTimeout> | null) => {
    if (t !== null) clearTimeout(t);
    return null;
  };
  const show = () => {
    showTimer = null;
    visible = true;
    shownAt = now();
    onChange(true);
  };
  const hide = () => {
    hideTimer = null;
    visible = false;
    onChange(false);
  };

  return {
    set(next) {
      if (next === active) return;
      active = next;
      if (active) {
        hideTimer = clear(hideTimer); // bận lại trước khi kịp ẩn: giữ nguyên chỉ báo
        if (!visible && showTimer === null) showTimer = setTimeout(show, delayMs);
      } else {
        showTimer = clear(showTimer); // xong trước ngưỡng: không bao giờ hiện
        if (visible && hideTimer === null) {
          const left = minVisibleMs - (now() - shownAt);
          if (left > 0) hideTimer = setTimeout(hide, left);
          else hide();
        }
      }
    },
    dispose() {
      showTimer = clear(showTimer);
      hideTimer = clear(hideTimer);
    },
  };
}

/** `active` = đang bận (vd. đang gọi API); trả về có nên hiện chỉ báo không. */
export function useDelayedFlag(active: boolean, options?: DelayedFlagOptions): boolean {
  const [visible, setVisible] = useState(false);
  const flag = useRef<DelayedFlag | null>(null);
  const activeRef = useRef(active); // flag tạo lại (đổi tuỳ chọn) giữa lúc đang bận vẫn biết trạng thái hiện tại
  const delayMs = options?.delayMs;
  const minVisibleMs = options?.minVisibleMs;

  useEffect(() => {
    const f = createDelayedFlag(setVisible, { delayMs, minVisibleMs });
    flag.current = f;
    f.set(activeRef.current);
    return () => {
      f.dispose();
      flag.current = null;
      setVisible(false); // flag cũ đang hiện mà bị huỷ → không để chỉ báo kẹt
    };
  }, [delayMs, minVisibleMs]);

  useEffect(() => {
    activeRef.current = active;
    flag.current?.set(active);
  }, [active]);

  return visible;
}
