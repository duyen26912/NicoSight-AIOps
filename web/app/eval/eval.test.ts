// Phần tính / định dạng số của trang Đánh giá (G5-45).
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { BenchRun, EvalSummary, LevelScore } from "@/lib/types";

import {
  ablation,
  faultRows,
  formatCreated,
  formatDate,
  formatP,
  generalization,
  headline,
  heroBars,
  pairedTest,
  primarySplit,
  strongestBaseline,
  tableRuns,
  uncertainCount,
} from "./display";

const level = (ac1: number, ci: [number, number] = [ac1 - 0.1, Math.min(1, ac1 + 0.1)]): LevelScore => ({
  ac1,
  ac1_ci95: ci,
  ac3: ac1,
  ac3_ci95: ci,
  avg5: ac1,
});

function run(split: string, method: string, svc: number, fault: number, extra: Partial<BenchRun> = {}): BenchRun {
  const agent = method.startsWith("agent");
  return {
    split,
    split_kind: split === "test" || split === "generalization" ? "report" : "development",
    method,
    role: agent ? "agent" : "baseline",
    n: 30,
    errors: 0,
    git: "abc1234",
    created: "20261130T050557",
    predictions: null,
    model: null,
    cost_usd_total: null,
    service: level(svc),
    service_fault: level(fault),
    avg5_by_fault: { delay: svc, cpu: 1 },
    by_dataset: {},
    agent: agent
      ? {
          n: 30,
          valid_outputs: 29,
          grounding_mean: 1,
          path_valid_rate: 1,
          uncertain_rate: 0.1,
          uncertain_reasons: { none: 27, insufficient_sources: 3 },
          cost_usd_p50: 0.001,
          cost_usd_p90: 0.002,
          elapsed_s_p50: 13,
          elapsed_s_p90: 16,
        }
      : null,
    vs: {},
    vs_missing: [],
    paired: {},
    ...extra,
  };
}

function summary(runs: BenchRun[]): EvalSummary {
  return {
    ...mocks.evaluation,
    baselines: ["baro", "baro-rcaeval", "mmbaro", "reference-agent"],
    agent_methods: ["agent", "agent-norag"],
    runs,
  };
}

const cmp = (p: number, agentOnly = 4, baselineOnly = 0) => ({
  p,
  p_holm: p,
  agent_only: agentOnly,
  baseline_only: baselineOnly,
  baseline_git: "278a9d1",
});

describe("định dạng", () => {
  it("p-value và mốc chạy", () => {
    expect(formatP(0.125)).toBe("0.125");
    expect(formatP(2.98e-8)).toBe("< 0.001");
    expect(formatP(null)).toBe("—");
    expect(formatCreated("20261130T050557")).toBe("30/11/2026 05:05 UTC");
    expect(formatCreated("lạ")).toBe("lạ");
    expect(formatDate("2026-11-18")).toBe("18/11/2026");
  });
});

describe("chọn split và baseline", () => {
  it("chưa có Test thì Dev, có agent trên Test thì Test là số chính", () => {
    const dev = [run("dev", "agent", 1, 0.73), run("dev", "baro", 0.87, 0.53)];
    expect(primarySplit(summary(dev))).toBe("dev");
    expect(primarySplit(summary([...dev, run("test", "baro", 0.8, 0.5)]))).toBe("dev");
    expect(primarySplit(summary([...dev, run("test", "agent", 0.9, 0.7)]))).toBe("test");
  });

  it("mốc so chính là baseline có AC@1 service cao nhất, kể cả reference-agent khi có", () => {
    const runs = [
      run("dev", "agent", 1, 0.73),
      run("dev", "baro", 0.87, 0.53),
      run("dev", "baro-rcaeval", 0.133, 0.1),
      run("dev", "mmbaro", 0.133, 0.1),
    ];
    expect(strongestBaseline(summary(runs), "dev")?.method).toBe("baro");
    const withRef = [...runs, run("dev", "reference-agent", 0.9, 0.6)];
    expect(strongestBaseline(summary(withRef), "dev")?.method).toBe("reference-agent");
    expect(strongestBaseline(summary(runs), "test")).toBeNull();
  });
});

const lvl = (p: number, agentOnly: number, baselineOnly: number) => ({
  p,
  p_holm: p,
  n: 30,
  agent_correct: 0,
  baseline_correct: 0,
  agent_only: agentOnly,
  baseline_only: baselineOnly,
});

describe("kết luận", () => {
  it("chỉ có vs mức service: kết luận theo service, nói rõ chưa có ý nghĩa thống kê", () => {
    const runs = [
      run("dev", "agent", 1, 0.733, { vs: { baro: cmp(0.125), mmbaro: cmp(2.98e-8, 26) } }),
      run("dev", "baro", 0.867, 0.533),
      run("dev", "mmbaro", 0.133, 0.1),
    ];
    const h = headline(summary(runs), "dev")!;
    expect(h.baseline?.method).toBe("baro");
    expect(h.primary.level).toBe("service");
    expect(h.significant).toBe(false);
    expect(h.sentence).toContain("so với baseline mạnh nhất BARO (nhóm)");
    expect(h.sentence).toContain("AC@1 service 1.000 so với 0.867 (McNemar p = 0.125");
    expect(h.sentence).toContain("chưa có ý nghĩa thống kê (p ≥ 0.05)");
    expect(h.weak.map((w) => w.method)).toEqual(["mmbaro"]);
  });

  it("có paired hai mức: reference-agent mạnh nhất, kết luận ở mức service + fault", () => {
    const runs = [
      run("dev", "agent", 1, 0.733, {
        vs: { baro: cmp(0.125) },
        paired: {
          baro: { baseline_predictions: "b.jsonl", baseline_git: null, service: lvl(0.125, 4, 0), service_fault: lvl(0.11, 8, 2) },
          "reference-agent": {
            baseline_predictions: "r.jsonl",
            baseline_git: null,
            service: lvl(1, 0, 0),
            service_fault: lvl(0.18, 7, 2),
          },
        },
      }),
      run("dev", "baro", 0.867, 0.533),
      run("dev", "reference-agent", 1, 0.567),
    ];
    const h = headline(summary(runs), "dev")!;
    expect(h.baseline?.method).toBe("reference-agent");
    expect(h.primary.level).toBe("service_fault");
    expect(h.primary.test?.p).toBe(0.18);
    expect(h.tests.service.test?.p).toBe(1);
    expect(h.significant).toBe(false);
    expect(h.sentence).toContain("AC@1 service + fault type 0.733 so với 0.567 (McNemar p = 0.180; agent đúng riêng 7");
    expect(h.sentence).toContain("AC@1 service 1.000 so với 1.000 (McNemar p = 1.000)");
    expect(pairedTest(runs[0], "baro", "service_fault")?.p).toBe(0.11);
    expect(pairedTest(runs[0], "mmbaro", "service")).toBeNull();
  });

  it("có ý nghĩa khi p < 0.05; thiếu McNemar thì nói chưa có kiểm định", () => {
    const sig = [run("test", "agent", 0.95, 0.75, { vs: { baro: cmp(0.01, 8, 1) } }), run("test", "baro", 0.8, 0.5)];
    const h = headline(summary(sig), "test")!;
    expect(h.significant).toBe(true);
    expect(h.kind).toBe("report");
    expect(h.sentence).toContain("có ý nghĩa thống kê");
    const none = [run("dev", "agent", 0.9, 0.7), run("dev", "baro", 0.8, 0.5)];
    expect(headline(summary(none), "dev")!.sentence).toContain("chưa có kiểm định McNemar");
    expect(headline(summary([run("dev", "baro", 0.8, 0.5)]), "dev")).toBeNull();
  });
});

describe("biểu đồ và khối phụ", () => {
  it("cột theo thứ tự agent → baseline, CI thành khoảng lỗi; method chưa chạy vào missing", () => {
    const { bars, missing } = heroBars(summary([run("dev", "agent", 1, 0.7), run("dev", "baro", 0.8, 0.5)]), "dev");
    expect(bars.map((b) => b.method)).toEqual(["agent", "baro"]);
    expect(bars[0].serviceErr![0]).toBeCloseTo(0.1);
    expect(bars[0].serviceErr![1]).toBeCloseTo(0);
    expect(missing).toEqual(["baro-rcaeval", "mmbaro", "reference-agent"]);
  });

  it("ablation cảnh báo khi khác commit; theo fault gộp khoá hai bên", () => {
    const runs = [
      run("dev", "agent", 1, 0.733, { git: "1d1abb9-dirty" }),
      run("dev", "agent-norag", 0.967, 0.233, { git: "90de963-dirty" }),
    ];
    const a = ablation(summary(runs), "dev")!;
    expect(a.delta).toBeCloseTo(0.5);
    expect(a.sameCommit).toBe(false);
    const same = [run("dev", "agent", 1, 0.7), run("dev", "agent-norag", 1, 0.5)];
    expect(ablation(summary(same), "dev")!.sameCommit).toBe(true);
    const rows = faultRows(run("dev", "agent", 1, 0.7), run("dev", "baro", 0.8, 0.5, { avg5_by_fault: { loss: 0.9 } }));
    expect(rows.map((r) => r.fault)).toEqual(["cpu", "delay", "loss"]);
    expect(rows[2]).toMatchObject({ agent: null, baseline: 0.9 });
  });

  it("uncertain, generalization, thứ tự bảng", () => {
    const r = run("dev", "agent", 1, 0.7);
    expect(uncertainCount(r.agent!)).toBe(3);
    expect(generalization(summary([r]))).toBeNull();
    const g = generalization(summary([run("generalization", "agent", 0.6, 0.4)]))!;
    expect(g.validRate).toBeCloseTo(29 / 30);
    const order = tableRuns(summary([run("dev", "baro", 0.8, 0.5), r, run("train", "agent", 0.8, 0.4)]));
    expect(order.map((x) => `${x.split}/${x.method}`)).toEqual(["train/agent", "dev/agent", "dev/baro"]);
  });
});

describe("mock = dashboard.json đã commit", () => {
  it("có Dev của agent và baro, live / safety ghi nguồn chép tay", () => {
    const d = mocks.evaluation;
    expect(headline(d, primarySplit(d))?.baseline?.method).toBeTruthy();
    expect(d.live.source).toContain("viết tay");
    expect(d.safety.metrics.length).toBeGreaterThan(0);
  });
});
