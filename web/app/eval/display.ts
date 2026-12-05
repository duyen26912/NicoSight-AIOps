// Phần tính và định dạng số của trang Đánh giá (G5-45): hàm thuần, test ở eval.test.ts.
// Nguyên tắc: mọi số lấy từ GET /eval/summary (eval/results/dashboard.json), không chấm lại; so sánh chính luôn với
// baseline MẠNH NHẤT cùng split (AC@1 service cao nhất), không bao giờ với baseline yếu.
import type { AgentQuality, BaselineComparison, BenchRun, EvalSummary, LevelScore, SplitKind } from "@/lib/types";

/** Method agent chính của nhóm; `agent-norag` chỉ dùng cho ablation. */
export const AGENT = "agent";
export const AGENT_NORAG = "agent-norag";
export const ALPHA = 0.05;
/** PRD §9: grounding ≥ 95%, path hợp lệ ≥ 90%, chi phí median ≤ 0.10 USD, Generalization output hợp lệ ≥ 95%. */
export const TARGET = { grounding: 0.95, path: 0.9, costP50: 0.1, validOutput: 0.95 } as const;

const METHOD_LABEL: Record<string, string> = {
  agent: "Agent (Nico AI)",
  "agent-norag": "Agent không RAG",
  baro: "BARO (nhóm)",
  "baro-rcaeval": "BARO (RCAEval)",
  mmbaro: "MM-BARO",
  "reference-agent": "Reference agent",
};

export function methodLabel(method: string): string {
  return METHOD_LABEL[method] ?? method;
}

const SPLIT_LABEL: Record<string, string> = {
  train: "Train",
  dev: "Dev",
  test: "Test",
  generalization: "Generalization Test",
};

export function splitLabel(split: string): string {
  return SPLIT_LABEL[split] ?? split;
}

export const KIND_LABEL: Record<SplitKind, string> = {
  development: "Số phát triển (Dev)",
  report: "Số báo cáo (Test)",
};

const FAULT_LABEL: Record<string, string> = {
  cpu: "CPU",
  mem: "Memory",
  disk: "Disk",
  delay: "Delay",
  loss: "Loss",
  socket: "Socket",
};

export function faultLabel(fault: string): string {
  return FAULT_LABEL[fault] ?? fault;
}

// ---------------- định dạng ----------------
export function formatScore(v: number | null | undefined): string {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toFixed(3);
}

export function formatCi(ci: number[] | null | undefined): string {
  return ci && ci.length === 2 ? `[${ci[0].toFixed(2)}, ${ci[1].toFixed(2)}]` : "";
}

export function formatPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  return `${Number((v * 100).toFixed(1))}%`;
}

/** p-value: rất nhỏ thì "< 0.001", còn lại 3 chữ số. */
export function formatP(p: number | null | undefined): string {
  if (p === null || p === undefined || !Number.isFinite(p)) return "—";
  if (p < 0.001) return "< 0.001";
  return p.toFixed(3);
}

export function formatUsd(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  return `$${v.toFixed(v >= 0.01 ? 3 : 4)}`;
}

export function formatSeconds(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  return `${v.toFixed(1)} s`;
}

/** "2026-11-18" → "18/11/2026"; chuỗi khác giữ nguyên. */
export function formatDate(date: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : date;
}

/** "20261130T050557" (UTC) → "30/11/2026 05:05 UTC". */
export function formatCreated(created: string | null | undefined): string {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(created ?? "");
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]} UTC` : (created ?? "—");
}

export function isSignificant(p: number | null | undefined): boolean {
  return p !== null && p !== undefined && Number.isFinite(p) && p < ALPHA;
}

// ---------------- chọn split / run ----------------
export function findRun(data: EvalSummary, split: string, method: string): BenchRun | null {
  return data.runs.find((r) => r.split === split && r.method === method) ?? null;
}

/** Split hiện chính: Test khi đã có lần chạy agent trên Test, không thì Dev. */
export function primarySplit(data: EvalSummary): "test" | "dev" {
  return findRun(data, "test", AGENT) ? "test" : "dev";
}

/** Baseline mạnh nhất trên split: AC@1 service cao nhất (hoà: service + fault cao hơn, rồi theo thứ tự `baselines`). */
export function strongestBaseline(data: EvalSummary, split: string): BenchRun | null {
  const order = (m: string) => {
    const i = data.baselines.indexOf(m);
    return i < 0 ? data.baselines.length : i;
  };
  const runs = data.runs.filter((r) => r.split === split && r.role === "baseline" && r.service);
  runs.sort(
    (a, b) =>
      b.service!.ac1 - a.service!.ac1 ||
      (b.service_fault?.ac1 ?? -1) - (a.service_fault?.ac1 ?? -1) ||
      order(a.method) - order(b.method),
  );
  return runs[0] ?? null;
}

// ---------------- biểu đồ hero ----------------
export interface HeroBar {
  method: string;
  label: string;
  role: "agent" | "baseline";
  service: number | null;
  serviceFault: number | null;
  /** [khoảng dưới, khoảng trên] tính từ giá trị (ErrorBar bất đối xứng của recharts). */
  serviceErr: [number, number] | null;
  serviceFaultErr: [number, number] | null;
  serviceCi: number[] | null;
  serviceFaultCi: number[] | null;
}

function err(level: LevelScore | null): [number, number] | null {
  const ci = level?.ac1_ci95;
  if (!level || !ci || ci.length !== 2) return null;
  return [Math.max(0, level.ac1 - ci[0]), Math.max(0, ci[1] - level.ac1)];
}

/** Một cột nhóm cho mỗi method đã chạy (agent trước, baseline theo thứ tự); method chưa chạy vào `missing`. */
export function heroBars(data: EvalSummary, split: string): { bars: HeroBar[]; missing: string[] } {
  const bars: HeroBar[] = [];
  const missing: string[] = [];
  for (const method of [AGENT, ...data.baselines]) {
    const run = findRun(data, split, method);
    if (!run) {
      missing.push(method);
      continue;
    }
    bars.push({
      method,
      label: methodLabel(method),
      role: run.role,
      service: run.service?.ac1 ?? null,
      serviceFault: run.service_fault?.ac1 ?? null,
      serviceErr: err(run.service),
      serviceFaultErr: err(run.service_fault),
      serviceCi: run.service?.ac1_ci95 ?? null,
      serviceFaultCi: run.service_fault?.ac1_ci95 ?? null,
    });
  }
  return { bars, missing };
}

// ---------------- kết luận ----------------
/** Baseline chạy đúng cách chuẩn bị dữ liệu của main.py RCAEval: trên RE2-OB cho AC@1 rất thấp (0.133 trên Dev). */
export const RCAEVAL_PREP = new Set(["baro-rcaeval", "mmbaro"]);

export interface Headline {
  split: string;
  kind: SplitKind;
  agent: BenchRun;
  baseline: BenchRun | null;
  comparison: BaselineComparison | null;
  significant: boolean;
  sentence: string;
  /** Baseline kiểu RCAEval thấp hơn baseline mạnh nhất > 0.2: chú thích vì sao không dùng làm mốc. */
  weak: BenchRun[];
}

export function headline(data: EvalSummary, split: string): Headline | null {
  const agent = findRun(data, split, AGENT);
  if (!agent || !agent.service) return null;
  const baseline = strongestBaseline(data, split);
  const comparison = baseline ? (agent.vs[baseline.method] ?? null) : null;
  const significant = isSignificant(comparison?.p);
  const where = `Trên ${splitLabel(split)} (${agent.n} case)`;
  let sentence: string;
  if (!baseline || !baseline.service) {
    sentence = `${where}, agent đạt AC@1 service ${formatScore(agent.service.ac1)}; chưa có baseline nào chạy đủ split để so.`;
  } else {
    const diff = agent.service.ac1 - baseline.service.ac1;
    const verb = diff > 0 ? "cao hơn" : diff < 0 ? "thấp hơn" : "bằng";
    const base = `${where}, agent đạt AC@1 service ${formatScore(agent.service.ac1)}, ${verb} baseline mạnh nhất ${methodLabel(baseline.method)} (${formatScore(baseline.service.ac1)})`;
    if (!comparison) {
      sentence = `${base}; chưa có kiểm định McNemar với baseline này.`;
    } else {
      const counts = `agent đúng riêng ${comparison.agent_only} case, baseline đúng riêng ${comparison.baseline_only} case`;
      sentence = significant
        ? `${base}; McNemar p = ${formatP(comparison.p)} (${counts}): khác biệt có ý nghĩa thống kê.`
        : `${base}; McNemar p = ${formatP(comparison.p)} (${counts}): chưa có ý nghĩa thống kê (p ≥ ${ALPHA}).`;
    }
  }
  const weak = baseline?.service
    ? data.runs.filter(
        (r) =>
          r.split === split &&
          RCAEVAL_PREP.has(r.method) &&
          r.service !== null &&
          r.service.ac1 < baseline.service!.ac1 - 0.2,
      )
    : [];
  return { split, kind: agent.split_kind, agent, baseline, comparison, significant, sentence, weak };
}

// ---------------- chất lượng agent, ablation, theo fault ----------------
export function uncertainCount(q: AgentQuality): number {
  return Object.entries(q.uncertain_reasons)
    .filter(([k]) => k !== "none")
    .reduce((s, [, v]) => s + v, 0);
}

export interface Ablation {
  full: BenchRun;
  norag: BenchRun;
  /** service + fault: agent − agent không RAG. */
  delta: number | null;
  /** Hai lần chạy khác commit: chênh lệch có thể do code khác, không chỉ do RAG. */
  sameCommit: boolean;
}

export function ablation(data: EvalSummary, split: string): Ablation | null {
  const full = findRun(data, split, AGENT);
  const norag = findRun(data, split, AGENT_NORAG);
  if (!full || !norag) return null;
  const a = full.service_fault?.ac1;
  const b = norag.service_fault?.ac1;
  const commit = (g: string | null) => (g ?? "").replace(/-dirty$/, "");
  return {
    full,
    norag,
    delta: a !== undefined && b !== undefined ? a - b : null,
    sameCommit: commit(full.git) !== "" && commit(full.git) === commit(norag.git) && !full.git?.endsWith("-dirty"),
  };
}

export interface FaultRow {
  fault: string;
  label: string;
  agent: number | null;
  baseline: number | null;
}

export function faultRows(agent: BenchRun, baseline: BenchRun | null): FaultRow[] {
  const faults = [...new Set([...Object.keys(agent.avg5_by_fault), ...Object.keys(baseline?.avg5_by_fault ?? {})])].sort();
  return faults.map((f) => ({
    fault: f,
    label: faultLabel(f),
    agent: agent.avg5_by_fault[f] ?? null,
    baseline: baseline?.avg5_by_fault[f] ?? null,
  }));
}

/** Generalization: tỉ lệ output hợp lệ của agent (mục tiêu ≥ 95%); null khi chưa chạy. */
export function generalization(data: EvalSummary): { run: BenchRun; validRate: number | null } | null {
  const run = findRun(data, "generalization", AGENT);
  if (!run) return null;
  const q = run.agent;
  return { run, validRate: q && q.n ? q.valid_outputs / q.n : null };
}

/** Bảng đầy đủ: theo thứ tự split của file, trong split agent trước rồi baseline theo `baselines`. */
export function tableRuns(data: EvalSummary): BenchRun[] {
  const methodOrder = [...data.agent_methods, ...data.baselines];
  const rank = (m: string) => {
    const i = methodOrder.indexOf(m);
    return i < 0 ? methodOrder.length : i;
  };
  const splitRank = (s: string) => {
    const i = data.splits.indexOf(s);
    return i < 0 ? data.splits.length : i;
  };
  return [...data.runs].sort((a, b) => splitRank(a.split) - splitRank(b.split) || rank(a.method) - rank(b.method));
}
