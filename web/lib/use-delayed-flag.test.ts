// Spec F7 / AC F7.2: chỉ báo chỉ hiện sau 500 ms bận và giữ ≥ 200 ms.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createDelayedFlag } from "@/lib/use-delayed-flag";

describe("createDelayedFlag", () => {
  let changes: boolean[];
  let flag: ReturnType<typeof createDelayedFlag>;

  beforeEach(() => {
    vi.useFakeTimers();
    changes = [];
    flag = createDelayedFlag((v) => changes.push(v), {}, () => Date.now());
  });
  afterEach(() => {
    flag.dispose();
    vi.useRealTimers();
  });

  it("never shows for work shorter than 500 ms (normal poll)", () => {
    flag.set(true);
    vi.advanceTimersByTime(499);
    flag.set(false);
    vi.advanceTimersByTime(2000);
    expect(changes).toEqual([]);
  });

  it("shows after 500 ms of continuous work", () => {
    flag.set(true);
    vi.advanceTimersByTime(500);
    expect(changes).toEqual([true]);
  });

  it("stays visible at least 200 ms once shown", () => {
    flag.set(true);
    vi.advanceTimersByTime(500); // hiện
    vi.advanceTimersByTime(50);
    flag.set(false); // xong sau 50 ms hiển thị
    vi.advanceTimersByTime(149);
    expect(changes).toEqual([true]);
    vi.advanceTimersByTime(1);
    expect(changes).toEqual([true, false]);
  });

  it("hides immediately when it has already been visible ≥ 200 ms", () => {
    flag.set(true);
    vi.advanceTimersByTime(900);
    flag.set(false);
    expect(changes).toEqual([true, false]);
  });

  it("does not flicker when work restarts during the minimum-visible window", () => {
    flag.set(true);
    vi.advanceTimersByTime(500);
    flag.set(false);
    vi.advanceTimersByTime(100);
    flag.set(true); // lượt poll kế bắt đầu trước khi kịp ẩn
    vi.advanceTimersByTime(1000);
    expect(changes).toEqual([true]);
  });

  it("ignores repeated calls with the same value", () => {
    flag.set(true);
    vi.advanceTimersByTime(300);
    flag.set(true); // không khởi động lại bộ đếm 500 ms
    vi.advanceTimersByTime(200);
    expect(changes).toEqual([true]);
  });

  it("dispose cancels pending timers", () => {
    flag.set(true);
    flag.dispose();
    vi.advanceTimersByTime(1000);
    expect(changes).toEqual([]);
  });
});
