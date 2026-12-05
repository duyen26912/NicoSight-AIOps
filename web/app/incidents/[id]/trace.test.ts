import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { AgentStep } from "@/lib/types";

import {
  alertGroup,
  argsSummary,
  buildRuns,
  buildStages,
  checklistsOf,
  formatCost,
  formatDuration,
  parseChecklist,
  parseLlmReply,
  parseVerdict,
  payloadText,
  ragDocuments,
  rankingTable,
  roundUsage,
  spanMs,
  toolName,
  toolResult,
} from "./trace";

const { done, empty } = mocks.trace;

function step(seq: number, name: string, over: Partial<AgentStep> = {}): AgentStep {
  return {
    seq,
    parent_seq: null,
    name,
    kind: "span",
    stage: "investigate",
    status: "ok",
    status_message: null,
    started_at: "2026-11-20T02:01:00Z",
    ended_at: "2026-11-20T02:01:01Z",
    duration_ms: 1000,
    input: null,
    metadata: null,
    output: null,
    model: null,
    tokens: 0,
    cost_usd: 0,
    ...over,
  };
}

describe("định dạng", () => {
  it("thời gian", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(600)).toBe("600 ms");
    expect(formatDuration(48_000)).toBe("48.0 s");
    expect(formatDuration(125_000)).toBe("2 phút 5 s");
    expect(formatDuration(59_990)).toBe("1 phút 0 s");
  });

  it("chi phí", () => {
    expect(formatCost(0)).toBe("$0");
    expect(formatCost(0.000002)).toBe("< $0.001");
    expect(formatCost(0.04)).toBe("$0.040");
  });
});

describe("payload", () => {
  it("rỗng, bị cắt, chuỗi JSON, chữ thường", () => {
    expect(payloadText(null)).toBeNull();
    expect(payloadText({ _truncated: true, chars: 9000, preview: "abc…" })).toBe("abc…");
    expect(payloadText('{"a":1}')).toBe('{\n  "a": 1\n}');
    expect(payloadText("không phải JSON")).toBe("không phải JSON");
  });

  it("tóm tắt tham số tool", () => {
    expect(argsSummary({ service: "paymentservice", minutes: 15 })).toBe("service=paymentservice, minutes=15");
    expect(argsSummary(null)).toBe("");
  });
});

describe("parseLlmReply", () => {
  it("JSON gọi tool và JSON kết luận", () => {
    expect(parseLlmReply('{"thought":"xem pod","tool_calls":[{"name":"get_pod_status"}]}')).toMatchObject({
      thought: "xem pod",
      toolCalls: ["get_pod_status"],
      rootCause: null,
    });
    expect(parseLlmReply('{"root_cause":"paymentservice","fault_type":"mem"}')).toMatchObject({
      rootCause: "paymentservice",
      faultType: "mem",
    });
  });

  it("native tool calling", () => {
    const reply = parseLlmReply({ content: "cần log", tool_calls: [{ name: "get_error_logs", arguments: "{}" }] });
    expect(reply).toMatchObject({ thought: "cần log", toolCalls: ["get_error_logs"] });
  });

  it("JSON bị cắt dở vẫn vớt được trường", () => {
    expect(parseLlmReply('{"root_cause": "paymentservice", "evidence_ids": ["m-1…')).toMatchObject({
      rootCause: "paymentservice",
      thought: null,
    });
    expect(parseLlmReply(null)).toMatchObject({ thought: null, toolCalls: [] });
  });
});

describe("buildRuns (mock 3 vòng)", () => {
  const [run, ...rest] = buildRuns(done.steps);

  it("một run, ba vòng, tool gán theo thứ tự", () => {
    expect(rest).toHaveLength(0);
    expect(run.rootCause).toBe("paymentservice");
    expect(run.rounds.map((r) => r.number)).toEqual([1, 2, 3]);
    expect(run.rounds[0].tools.map(toolName)).toEqual(["get_pod_status", "get_error_logs"]);
    expect(run.rounds[1].tools).toHaveLength(0);
    expect(run.rounds[0].reply.thought).toContain("OOMKilled");
    expect(roundUsage(run.rounds[0])).toEqual({ tokens: 1200, cost: 0.0133 });
  });

  it("checklist bị trả lại một lần rồi đạt", () => {
    expect(run.rounds[0].checklist).toBeNull();
    const [first, last] = checklistsOf(run);
    expect(first.accepted).toBe(false);
    expect(first.items.map((i) => i.ok)).toEqual([false, true, true]);
    expect(first.items[0].detail).toBe("3/5, chưa xét: currencyservice, cartservice");
    expect(last.accepted).toBe(true);
    expect(last.items.map((i) => i.ok)).toEqual([true, true, true]);
  });

  it("run ×3: mỗi investigate một run, theo run_index, bước không lẫn nhau", () => {
    const steps = [2, 0, 1].flatMap((index, n) => {
      const base = n * 10 + 1;
      return [
        step(base, "investigate", { metadata: { run_index: index }, output: { root_cause: `s${index}` } }),
        step(base + 1, "iteration-1", { parent_seq: base }),
        step(base + 2, "tool:get_error_logs", { parent_seq: base }),
      ];
    });
    const runs = buildRuns(steps);
    expect(runs.map((r) => r.rootCause)).toEqual(["s0", "s1", "s2"]);
    expect(runs.every((r) => r.rounds.length === 1 && r.rounds[0].tools.length === 1)).toBe(true);
    expect(buildStages({ steps }).map((s) => s.key)).toContain("consensus");
  });

  it("checklist output bị cắt → không đoán", () => {
    const list = parseChecklist(step(1, "checklist", { output: { _truncated: true, chars: 9000, preview: "" } }));
    expect(list.items.map((i) => i.ok)).toEqual([null, null, null]);
    expect(list.accepted).toBe(false);
  });
});

describe("bước lỗi", () => {
  const bad = step(3, "tool:get_pod_status", { status: "warning", output: { ok: false, error: "timeout" } });

  it("tool lỗi mang lý do", () => {
    expect(toolResult(bad)).toMatchObject({ ok: false, error: "timeout" });
    expect(toolResult(step(4, "tool:x", { status: "error", status_message: "Boom" }))).toMatchObject({ ok: false, error: "Boom" });
  });

  it("chặng nhận trạng thái xấu nhất, đang chạy được ưu tiên", () => {
    const stageOf = (steps: AgentStep[]) => buildStages({ steps }).find((s) => s.key === "investigate");
    expect(stageOf([step(1, "investigate"), bad])?.status).toBe("warning");
    const running = step(5, "iteration-1", { status: "running", ended_at: null });
    expect(stageOf([bad, running])?.status).toBe("running");
    expect(spanMs([bad, running])).toBeNull();
  });
});

describe("trạng thái chặng điều tra khi checklist cuối đã đạt", () => {
  const passed = { output: { accepted: true, missing: [] } };
  const base = [step(1, "investigate"), step(2, "iteration-1", { parent_seq: 1 })];
  const rejected = (status: AgentStep["status"]) =>
    step(3, "checklist", { parent_seq: 1, status, output: { accepted: false, missing: ["thiếu nguồn"] } });
  const final = [step(5, "iteration-2", { parent_seq: 1 }), step(6, "checklist", { parent_seq: 1, ...passed })];
  const status = (steps: AgentStep[]) => buildStages({ steps }).find((s) => s.key === "investigate")?.status;

  it("lần bị trả lại không còn là cảnh báo", () => {
    expect(status([...base, rejected("warning"), ...final])).toBe("ok");
  });

  it("không che tool cảnh báo / lỗi hay checklist lỗi", () => {
    const tool = (s: AgentStep["status"]) => step(4, "tool:get_error_logs", { parent_seq: 1, status: s });
    expect(status([...base, rejected("warning"), tool("warning"), ...final])).toBe("warning");
    expect(status([...base, rejected("warning"), tool("error"), ...final])).toBe("error");
    expect(status([...base, rejected("error"), ...final])).toBe("error");
  });

  it("run khác chưa đạt vẫn cảnh báo", () => {
    const other = [step(7, "investigate"), step(8, "iteration-1", { parent_seq: 7 }), { ...rejected("warning"), seq: 9, parent_seq: 7 }];
    expect(status([...base, rejected("warning"), ...final, ...other])).toBe("warning");
  });
});

describe("chặng (mock)", () => {
  it("×1: đủ chặng, không có self-consistency", () => {
    const stages = buildStages(done);
    expect(stages.map((s) => s.key)).toEqual(["alert", "evidence", "investigate", "rag", "verify", "propose"]);
    expect(stages.find((s) => s.key === "investigate")?.actor).toBe("llm");
    expect(stages.find((s) => s.key === "investigate")?.status).toBe("ok");
  });

  it("trace rỗng chỉ còn chặng alert", () => {
    expect(buildStages(empty).map((s) => s.key)).toEqual(["alert"]);
    expect(buildRuns(empty.steps)).toEqual([]);
    expect(rankingTable(empty.steps)).toEqual({ methods: [], rows: [] });
    expect(empty.trace_url).toBeNull();
  });

  it("bảng xếp hạng chỉ có cột phương pháp có thật", () => {
    const table = rankingTable(done.steps);
    expect(table.methods).toEqual(["baro"]);
    expect(table.rows).toHaveLength(5);
    expect(table.rows[0]).toMatchObject({ rank: 1, service: "paymentservice" });
  });

  it("RAG và Verifier", () => {
    expect(ragDocuments(done.steps)).toEqual(["rb-02-memory-oom#phan-biet", "re1-ob-0002"]);
    const verdict = parseVerdict(done.steps.find((s) => s.name === "grounding") as AgentStep);
    expect(verdict).toMatchObject({ confidence: "high", grounded: ["m-1", "l-1", "t-1"], droppedIds: [] });
  });

  it("gom alert theo thời gian", () => {
    const alerts = mocks.incidentById["inc-7f3a9c21d0"].alerts;
    const group = alertGroup([...alerts].reverse());
    expect(group.alerts[0].id).toBe("al_1");
    expect(group.services).toEqual(["paymentservice", "checkoutservice", "frontend"]);
    expect(group.windowMs).toBe(120_000);
  });
});
