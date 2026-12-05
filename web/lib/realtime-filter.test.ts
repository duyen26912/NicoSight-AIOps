import { describe, expect, it } from "vitest";

import { refetchesIncident, refetchesTrace } from "./realtime-filter";

const step = { type: "diagnosis.step", incident_id: "inc-1" } as const;
const updated = { type: "incident.updated", incident_id: "inc-1" } as const;

describe("lọc sự kiện realtime", () => {
  it("diagnosis.step không làm tải lại danh sách / chi tiết", () => {
    expect(refetchesIncident(step)).toBe(false);
    expect(refetchesIncident(step, "inc-1")).toBe(false);
    expect(refetchesIncident(updated)).toBe(true);
    expect(refetchesIncident(updated, "inc-2")).toBe(false);
    expect(refetchesIncident({ type: "ready" }, "inc-2")).toBe(true);
  });

  it("trace chỉ nghe bước của incident đang xem và lúc nối lại", () => {
    expect(refetchesTrace(step, "inc-1")).toBe(true);
    expect(refetchesTrace(step, "inc-2")).toBe(false);
    expect(refetchesTrace(updated, "inc-1")).toBe(false);
    expect(refetchesTrace({ type: "sync.required" }, "inc-1")).toBe(true);
  });
});
