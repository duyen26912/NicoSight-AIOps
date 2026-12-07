import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { AgentStep } from "@/lib/types";

import { formatCostPrecise, toolResult, traceCost } from "./trace";
import { droppedGroups, parseEdge, verifierFromRca, verifierFromStep } from "./verifier";

describe("Verifier (G6-17, chủ đề B)", () => {
  it("rca.verification: nguồn, ID bị bỏ theo lý do / phạm vi, cạnh bị bác", () => {
    const rca = mocks.incidentById["inc-c41d0e9b52"].rca;
    expect(rca?.verification).toBeTruthy();
    const view = verifierFromRca(rca!.verification!);
    expect(view.sources).toEqual(["metrics"]);
    expect(view.path).toBe("invalid");
    expect(view.badEdges).toEqual([{ caller: "cartservice", callee: "currencyservice" }]);
    expect(view.ruleReason).toBe("insufficient_sources");
    expect(droppedGroups(view.dropped)).toEqual([
      { scope: "conclusion", reason: "missing", ids: ["l-9"] },
      { scope: "conclusion", reason: "out_of_window", ids: ["t-3"] },
      { scope: "ruled_out", reason: "missing", ids: ["l-4"] },
    ]);
  });

  it("RCA cũ không có verification", () => {
    expect(mocks.incidentById["inc-9a0b1c2d3e"].rca?.verification ?? null).toBeNull();
  });

  it("output bước grounding mới: đủ trường", () => {
    const view = verifierFromStep({
      grounded: 40,
      grounded_ids: ["m-1", "l-1"],
      dropped_ids: ["t-9", "m-5"],
      dropped_reasons: { "t-9": "missing", "m-5": "out_of_window", "l-7": "missing" },
      ruled_out_dropped_ids: ["l-7"],
      bad_edges: ["frontend→adservice"],
      sources: ["logs", "metrics"],
      path_checked: true,
      path_valid: false,
      rule_reason: "path_invalid",
    });
    expect(view.groundedTotal).toBe(40);
    expect(view.dropped).toEqual([
      { id: "t-9", reason: "missing", scope: "conclusion" },
      { id: "m-5", reason: "out_of_window", scope: "conclusion" },
      { id: "l-7", reason: "missing", scope: "ruled_out" },
    ]);
    expect(view.badEdges).toEqual([{ caller: "frontend", callee: "adservice" }]);
    expect(view.path).toBe("invalid");
    expect(view.ruleReason).toBe("path_invalid");
  });

  it("output bước grounding trước G6-17: lý do / nguồn / path không rõ", () => {
    const step = mocks.traceById["inc-016e3985a6"].steps.find((s) => s.name === "grounding") as AgentStep;
    const view = verifierFromStep(step.output);
    expect(view.grounded).toEqual(["m-6", "m-42", "l-1", "l-11", "t-4"]);
    expect(view.sources).toBeNull();
    expect(view.path).toBeNull();
    expect(verifierFromStep({ dropped_ids: ["m-9"] }).dropped).toEqual([{ id: "m-9", reason: "unknown", scope: "conclusion" }]);
    expect(verifierFromStep({ path_checked: false, path_valid: false }).path).toBe("unchecked");
  });

  it("parseEdge", () => {
    expect(parseEdge("a→b")).toEqual({ caller: "a", callee: "b" });
    expect(parseEdge(["a", "b"])).toEqual({ caller: "a", callee: "b" });
    expect(parseEdge("ab")).toBeNull();
  });
});

describe("Trace đọc được (G6-17, chủ đề I)", () => {
  it("chi phí gồm embedding, so với trần, không làm tròn mất số", () => {
    expect(formatCostPrecise(0.002814)).toBe("$0.0028");
    expect(formatCostPrecise(0.00001112)).toBe("$0.000011");
    expect(formatCostPrecise(1)).toBe("$1");
    expect(formatCostPrecise(0)).toBe("$0");
    const cost = traceCost({ cost_usd: 0.002803, embedding_cost_usd: 0.00001112, budget_usd: 1 });
    expect(cost.total).toBeCloseTo(0.00281412);
    expect(cost.budget).toBe(1);
    expect(cost.detail).toContain("% trần");
    expect(traceCost({ cost_usd: 0.01 }).budget).toBeNull();
  });

  it("dòng tool có nội dung LLM đọc", () => {
    const tool = mocks.trace.done.steps.find((s) => s.name === "tool:get_pod_status") as AgentStep;
    expect(toolResult(tool).content).toContain("(cắt, còn 412 ký tự)");
  });
});
