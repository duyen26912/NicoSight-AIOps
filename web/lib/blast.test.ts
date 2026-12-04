import { describe, expect, it } from "vitest";

import { blastSummary, durationText, estimateText, podsText } from "./blast";
import type { BlastRadius } from "./types";

const b = (over: Partial<BlastRadius> = {}): BlastRadius => ({
  services: ["checkoutservice", "frontend"],
  services_basis: "topology live (trace)",
  pods: 1,
  pods_after: null,
  disruption: "none",
  disruption_basis: "",
  estimate_seconds: 40,
  estimate_basis: "median 3 lần restart paymentservice trước qua HITL",
  estimate_samples: 3,
  ...over,
});

describe("blast radius", () => {
  it("tóm tắt một dòng", () => {
    expect(blastSummary(b())).toBe("checkoutservice, frontend · 1 pod · không rớt request · ~40 s");
  });
  it("không service nào, scale, không có thời gian", () => {
    expect(blastSummary(b({ services: [], pods: 1, pods_after: 3, estimate_seconds: null, disruption: "brief" }))).toBe(
      "Không service nào khác · 1 → 3 pod · có thể rớt request chốc lát",
    );
  });
  it("thiếu số pod thì nói thiếu", () => {
    expect(podsText(b({ pods: null }))).toBe("? pod");
  });
  it("thời gian kèm cơ sở, thiếu thì nói thiếu", () => {
    expect(estimateText(b())).toBe("~40 s (median 3 lần restart paymentservice trước qua HITL)");
    expect(estimateText(b({ estimate_seconds: null, estimate_basis: "thiếu dữ liệu" }))).toBe(
      "Chưa ước lượng được thời gian (thiếu dữ liệu)",
    );
  });
  it("định dạng thời lượng", () => {
    expect(durationText(13)).toBe("~13 s");
    expect(durationText(120)).toBe("~2 phút");
    expect(durationText(150)).toBe("~2 phút 30 s");
  });
});
