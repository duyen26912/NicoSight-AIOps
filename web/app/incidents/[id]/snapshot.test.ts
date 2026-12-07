import { describe, expect, it } from "vitest";

import { logSnapshot, podSnapshot } from "./snapshot";

describe("podSnapshot / logSnapshot", () => {
  it("đọc ảnh chụp đã lưu; bằng chứng cũ không có thì null", () => {
    expect(podSnapshot({ ref: { tool: "k8s.pods" } })).toBeNull();
    expect(podSnapshot({ ref: { snapshot: { restarts: 2, ready: false, last_terminated_reason: "Error" } } })).toMatchObject({
      restarts: 2,
      ready: false,
      last_terminated_reason: "Error",
      phase: null,
    });
    expect(logSnapshot({ ref: { tool: "k8s.logs" } })).toBeNull();
    const l = logSnapshot({ ref: { lines: [{ at: "2026-12-06T15:00:00Z", pod: "p", previous: true, line: "ERROR x" }, { bad: 1 }], scanned: 40 } });
    expect(l?.lines).toEqual([{ at: "2026-12-06T15:00:00Z", pod: "p", previous: true, line: "ERROR x" }]);
    expect(l?.scanned).toBe(40);
  });
});
