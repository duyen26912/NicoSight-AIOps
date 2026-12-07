// "Quá trình chẩn đoán" (G5-31): gom danh sách bước phẳng của GET /incidents/{id}/trace (G5-30) thành các chặng, dựng
// vòng điều tra + checklist, đọc output của từng loại bước và định dạng thời gian / chi phí. Thuần, không UI — có unit
// test. `input` / `output` là `unknown` (backend redact + cắt ngắn): mọi hàm đọc đều chịu được thiếu trường.
import { TRACE_STAGE_VI } from "@/lib/i18n";
import type { AgentStep, AgentTrace, Alert, StepStatus } from "@/lib/types";

type Obj = Record<string, unknown>;

const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const obj = (v: unknown): Obj => (isObj(v) ? v : {});
const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

// ---------------- Định dạng ----------------

export function formatDuration(ms: number | null | undefined): string {
  if (ms == null) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = ms / 1000;
  if (s < 59.95) return `${s.toFixed(1)} s`;
  const total = Math.round(s);
  return `${Math.floor(total / 60)} phút ${total % 60} s`;
}

export function formatCost(usd: number): string {
  if (!usd) return "$0";
  return usd < 0.001 ? "< $0.001" : `$${usd.toFixed(3)}`;
}

export const formatTokens = (n: number): string => n.toLocaleString("vi-VN");

/** Chi phí không làm tròn mất số (G6-17: $0.002814 không thành "$0.003"): < $0.01 giữ 2 chữ số có nghĩa. */
export function formatCostPrecise(usd: number): string {
  if (!usd) return "$0";
  if (usd >= 0.01) return `$${Number(usd.toFixed(usd >= 1 ? 2 : 3))}`;
  return `$${usd.toFixed(Math.max(0, 1 - Math.floor(Math.log10(usd))))}`;
}

export interface TraceCost {
  llm: number;
  embedding: number;
  total: number;
  /** Trần chi phí / incident; null khi chưa tới Verifier hoặc backend cũ. */
  budget: number | null;
  detail: string;
}

/** Chi phí của lần chẩn đoán = LLM + embedding RAG (đúng cách backend cộng vào rca.cost_usd), kèm trần. */
export function traceCost(trace: Pick<AgentTrace, "cost_usd" | "embedding_cost_usd" | "budget_usd">): TraceCost {
  const llm = trace.cost_usd;
  const embedding = trace.embedding_cost_usd ?? 0;
  const total = Number((llm + embedding).toPrecision(6));
  const budget = trace.budget_usd ?? null;
  const share = budget ? ` (${Number(((total / budget) * 100).toPrecision(2))}% trần)` : "";
  return { llm, embedding, total, budget, detail: `LLM $${llm} + embedding $${embedding} = $${total}${share}` };
}

// ---------------- Payload ----------------

export interface Truncated {
  chars: number | null;
  preview: string;
}

/** Object quá dài backend thay bằng `{_truncated, chars, preview}`. */
export function truncated(value: unknown): Truncated | null {
  const v = obj(value);
  return v._truncated === true ? { chars: num(v.chars), preview: str(v.preview) ?? "" } : null;
}

/** Chuỗi JSON thu gọn cho khối "Xem chi tiết"; null khi không có gì để xem. */
export function payloadText(value: unknown): string | null {
  if (value == null || value === "") return null;
  const cut = truncated(value);
  if (cut) return cut.preview;
  if (typeof value === "string") {
    const parsed = parseJson(value);
    return parsed === undefined ? value : JSON.stringify(parsed, null, 2);
  }
  return JSON.stringify(value, null, 2);
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

/** Tóm tắt một dòng của input tool: `service=paymentservice, minutes=15`. */
export function argsSummary(input: unknown): string {
  const cut = truncated(input);
  if (cut) return cut.preview;
  return Object.entries(obj(input))
    .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(", ");
}

// ---------------- Lời gọi LLM ----------------

export interface LlmReply {
  thought: string | null;
  /** Tool LLM đòi gọi trong lượt này. */
  toolCalls: string[];
  /** Kết luận (khi lượt này trả root_cause). */
  rootCause: string | null;
  faultType: string | null;
}

const NO_REPLY: LlmReply = { thought: null, toolCalls: [], rootCause: null, faultType: null };

/** Lấy một trường chuỗi từ JSON bị cắt dở (không parse được). */
function looseField(text: string, key: string): string | null {
  const m = new RegExp(`"${key}"\\s*:\\s*"((?:[^"\\\\]|\\\\.)*)"`).exec(text);
  if (!m) return null;
  const value = parseJson(`"${m[1]}"`);
  return typeof value === "string" && value ? value : null;
}

const callNames = (v: unknown): string[] =>
  Array.isArray(v) ? v.map((c) => str(obj(c).name)).filter((n): n is string => n !== null) : [];

/**
 * Đọc output của bước `llm`: chuỗi JSON agent trả về, hoặc `{content, tool_calls}` khi dùng native tool calling.
 * Chuỗi bị cắt hay không phải JSON: vớt từng trường, chữ thường thì coi là suy luận.
 */
export function parseLlmReply(output: unknown): LlmReply {
  const cut = truncated(output);
  if (cut) return parseLlmReply(cut.preview);
  if (isObj(output)) {
    if ("content" in output) {
      const inner = parseLlmReply(output.content);
      const calls = callNames(output.tool_calls);
      return { ...inner, toolCalls: calls.length ? calls : inner.toolCalls };
    }
    return {
      thought: str(output.thought) ?? str(output.summary),
      toolCalls: callNames(output.tool_calls),
      rootCause: str(output.root_cause),
      faultType: str(output.fault_type),
    };
  }
  const text = str(output)?.trim();
  if (!text) return NO_REPLY;
  const body = text.replace(/^```(?:json)?\s*/, "").replace(/\s*```$/, "");
  const parsed = parseJson(body);
  if (isObj(parsed)) return parseLlmReply(parsed);
  if (!body.startsWith("{")) return { ...NO_REPLY, thought: body };
  return {
    thought: looseField(body, "thought") ?? looseField(body, "summary"),
    toolCalls: [],
    rootCause: looseField(body, "root_cause"),
    faultType: looseField(body, "fault_type"),
  };
}

// ---------------- Checklist ----------------

export interface ChecklistItem {
  key: "suspects" | "sources" | "path";
  label: string;
  /** null = không đọc được (output bị cắt). */
  ok: boolean | null;
  detail: string;
}

export interface Checklist {
  step: AgentStep;
  accepted: boolean;
  /** Lý do ép kết luận (max_iterations | budget | timeout). */
  forced: string | null;
  missing: string[];
  items: ChecklistItem[];
}

export function parseChecklist(step: AgentStep): Checklist {
  const out = obj(step.output);
  const items = isObj(out.items) ? out.items : null;
  const suspects = strings(items?.suspects);
  const unconsidered = strings(items?.unconsidered);
  const sources = strings(items?.sources);
  const badEdges = Array.isArray(items?.bad_edges) ? items.bad_edges.length : 0;
  const bool = (v: unknown) => (typeof v === "boolean" ? v : null);
  return {
    step,
    accepted: out.accepted === true,
    forced: str(out.forced),
    missing: strings(out.missing),
    items: [
      {
        key: "suspects",
        label: "Đã xét đủ nghi phạm",
        ok: items ? unconsidered.length === 0 : null,
        detail: !items
          ? "—"
          : `${suspects.length - unconsidered.length}/${suspects.length}${unconsidered.length ? `, chưa xét: ${unconsidered.join(", ")}` : ""}`,
      },
      {
        key: "sources",
        label: "Bằng chứng từ ít nhất 2 nguồn",
        ok: bool(items?.sources_ok),
        detail: sources.length ? `${sources.length} nguồn: ${sources.join(", ")}` : items ? "chưa có nguồn nào" : "—",
      },
      {
        key: "path",
        label: "Đường lan truyền khớp topology",
        ok: bool(items?.path_valid),
        detail: !items ? "—" : badEdges ? `${badEdges} cạnh không có trong topology` : "không có cạnh sai",
      },
    ],
  };
}

// ---------------- Vòng điều tra ----------------

export interface Round {
  /** Bước `iteration-N` (ReAct) hoặc `attempt-N` (investigator một lượt). */
  step: AgentStep;
  number: number;
  llm: AgentStep[];
  reply: LlmReply;
  tools: AgentStep[];
  /** Checklist xét kết luận của vòng này (chỉ vòng trả kết luận). */
  checklist: Checklist | null;
  forced: string | null;
}

export interface Run {
  /** Bước `investigate`; null khi trace thiếu bước bao ngoài. */
  step: AgentStep | null;
  index: number;
  rounds: Round[];
  rootCause: string | null;
  ranking: string[];
}

const isRound = (name: string) => /^(iteration|attempt)-\d+$/.test(name);

/**
 * Mỗi bước `investigate` là một run. Tool và checklist là con của investigate (không phải của iteration-N), nên gán theo
 * thứ tự `seq`: thuộc vòng mở gần nhất trước nó trong cùng run.
 */
export function buildRuns(steps: AgentStep[]): Run[] {
  const sorted = [...steps].sort((a, b) => a.seq - b.seq);
  const bySeq = new Map(sorted.map((s) => [s.seq, s]));
  const investigateOf = (s: AgentStep): number | null => {
    let at: AgentStep | undefined = s;
    while (at) {
      if (at.name === "investigate") return at.seq;
      at = at.parent_seq == null ? undefined : bySeq.get(at.parent_seq);
    }
    return null;
  };

  const runs = new Map<number | null, Run>();
  const runFor = (key: number | null): Run => {
    let run = runs.get(key);
    if (!run) {
      const step = key == null ? null : (bySeq.get(key) ?? null);
      const out = obj(step?.output);
      run = {
        step,
        index: num(obj(step?.metadata).run_index) ?? runs.size,
        rounds: [],
        rootCause: str(out.root_cause),
        ranking: strings(out.ranking),
      };
      runs.set(key, run);
    }
    return run;
  };

  for (const s of sorted) {
    if (s.name === "investigate") runFor(s.seq);
    else if (isRound(s.name)) {
      const run = runFor(investigateOf(s));
      run.rounds.push({
        step: s,
        number: Number(s.name.split("-")[1]),
        llm: [],
        reply: NO_REPLY,
        tools: [],
        checklist: null,
        forced: str(obj(s.metadata).forced),
      });
    } else if (s.name === "llm" || s.name === "checklist" || s.name.startsWith("tool:")) {
      const run = runFor(investigateOf(s));
      const round = run.rounds.findLast((r) => r.step.seq < s.seq);
      if (!round) continue;
      if (s.name === "llm") {
        round.llm.push(s);
        round.reply = parseLlmReply(s.output);
      } else if (s.name === "checklist") round.checklist = parseChecklist(s);
      else round.tools.push(s);
    }
  }
  return [...runs.values()].sort((a, b) => a.index - b.index);
}

export const checklistsOf = (run: Run): Checklist[] => run.rounds.flatMap((r) => (r.checklist ? [r.checklist] : []));

export const toolName = (step: AgentStep): string => step.name.replace(/^tool:/, "");

export function toolResult(step: AgentStep): {
  ok: boolean;
  error: string | null;
  evidenceIds: string[];
  references: string[];
  /** Phần đầu nội dung tool trả cho LLM (G6-17; bước cũ không có → null). Backend cắt kèm "… (cắt, còn N ký tự)". */
  content: string | null;
} {
  const out = obj(step.output);
  const failed = step.status === "error" || out.ok === false;
  return {
    ok: !failed,
    error: failed ? (str(out.error) ?? step.status_message) : null,
    evidenceIds: strings(out.evidence_ids),
    references: strings(out.references),
    content: str(out.content),
  };
}

/** Tổng token / chi phí của các lời gọi LLM trong một vòng. */
export const roundUsage = (round: Round): { tokens: number; cost: number } => ({
  tokens: round.llm.reduce((n, s) => n + s.tokens, 0),
  cost: round.llm.reduce((n, s) => n + s.cost_usd, 0),
});

// ---------------- Evidence layer, RAG, Verifier ----------------

export interface RankingRow {
  rank: number;
  service: string;
  score: number | null;
  perMethod: Record<string, number>;
}

/** Bảng xếp hạng của bước `ranking`. Cột phương pháp theo đúng khoá có trong `per_method` (hiện chỉ có BARO). */
export function rankingTable(steps: AgentStep[]): { methods: string[]; rows: RankingRow[] } {
  const output = steps.findLast((s) => s.name === "ranking")?.output;
  const rows: RankingRow[] = [];
  const methods = new Set<string>();
  for (const item of Array.isArray(output) ? output : []) {
    const r = obj(item);
    const service = str(r.service);
    if (!service) continue;
    const perMethod: Record<string, number> = {};
    for (const [k, v] of Object.entries(obj(r.per_method))) {
      const value = num(v);
      if (value === null) continue;
      perMethod[k] = value;
      methods.add(k);
    }
    rows.push({ rank: num(r.rank) ?? rows.length + 1, service, score: num(r.score), perMethod });
  }
  return { methods: [...methods], rows };
}

export interface Verdict {
  confidence: string | null;
  uncertainReason: string | null;
  grounded: string[];
  droppedIds: string[];
  badEdges: string[];
  citations: string[];
  droppedRefs: string[];
}

const edgeText = (e: unknown): string => (Array.isArray(e) ? e.join(" → ") : typeof e === "string" ? e : JSON.stringify(e));

export function parseVerdict(step: AgentStep): Verdict {
  const out = obj(step.output);
  return {
    confidence: str(out.confidence),
    uncertainReason: str(out.uncertain_reason),
    grounded: strings(out.grounded_ids),
    droppedIds: strings(out.dropped_ids),
    badEdges: Array.isArray(out.bad_edges) ? out.bad_edges.map(edgeText) : [],
    citations: strings(out.citations),
    droppedRefs: strings(out.dropped_refs),
  };
}

/** Tài liệu tra được (output của bước `rag`). */
export const ragDocuments = (steps: AgentStep[]): string[] => [
  ...new Set(steps.filter((s) => s.name === "rag").flatMap((s) => strings(obj(s.output).documents))),
];

// ---------------- Chặng ----------------

export type StageKey = keyof typeof TRACE_STAGE_VI;
export type ActorKind = "code" | "llm";

export interface Stage {
  key: StageKey;
  title: string;
  /** Bước do code (deterministic) hay LLM thực hiện. */
  actor: ActorKind;
  status: StepStatus;
  steps: AgentStep[];
  durationMs: number | null;
}

const STATUS_RANK: Record<StepStatus, number> = { ok: 0, warning: 1, error: 2, running: 3 };

export const worstStatus = (statuses: StepStatus[]): StepStatus =>
  statuses.reduce<StepStatus>((a, b) => (STATUS_RANK[b] > STATUS_RANK[a] ? b : a), "ok");

/** Thời gian của một chặng: từ bước bắt đầu sớm nhất tới bước kết thúc muộn nhất; đang chạy → null. */
export function spanMs(steps: AgentStep[]): number | null {
  if (!steps.length || steps.some((s) => !s.ended_at)) return null;
  const start = Math.min(...steps.map((s) => Date.parse(s.started_at)));
  const end = Math.max(...steps.map((s) => Date.parse(s.ended_at as string)));
  return Number.isFinite(end - start) ? Math.max(0, end - start) : null;
}

/**
 * Trạng thái chặng điều tra: checklist cuối của một run đã đạt thì cảnh báo của các lần bị trả lại trong run đó coi như
 * đã xử lý. Chỉ bỏ `warning` của bước checklist; bước checklist lỗi và cảnh báo / lỗi của bước khác (tool…) giữ nguyên.
 */
function investigateStatus(steps: AgentStep[]): StepStatus {
  const resolved = new Set(
    buildRuns(steps).flatMap((run) => {
      const checklists = checklistsOf(run);
      const last = checklists.at(-1);
      return last?.accepted && !last.missing.length ? checklists.map((c) => c.step.seq) : [];
    }),
  );
  return worstStatus(steps.map((s) => (s.status === "warning" && resolved.has(s.seq) ? "ok" : s.status)));
}

/**
 * Các chặng theo thứ tự đọc. "Alert → Incident" không nằm trong trace (lấy từ incident của trang) nên luôn có và không
 * mang bước nào. "Self-consistency" chỉ hiện khi có hơn một bước investigate. Chặng không có bước thì ẩn. `incident` /
 * `diagnose` (stage pipeline) là bao ngoài, không thành chặng.
 */
export function buildStages(trace: Pick<AgentTrace, "steps">): Stage[] {
  const steps = [...trace.steps].sort((a, b) => a.seq - b.seq);
  const of = (stage: AgentStep["stage"]) => steps.filter((s) => s.stage === stage);
  const investigate = of("investigate");
  const runs = investigate.filter((s) => s.name === "investigate");
  const plan: [StageKey, ActorKind, AgentStep[]][] = [
    ["evidence", "code", of("evidence")],
    ["investigate", "llm", investigate],
    ["rag", "code", of("rag")],
    ["verify", "code", of("verify")],
    ["consensus", "code", runs.length > 1 ? runs : []],
    ["propose", "code", of("propose")],
    ["other", "code", of("other")],
  ];
  return [
    { key: "alert", title: TRACE_STAGE_VI.alert, actor: "code", status: "ok", steps: [], durationMs: null },
    ...plan
      .filter(([, , list]) => list.length)
      .map(([key, actor, list]) => ({
        key,
        title: TRACE_STAGE_VI[key],
        actor,
        steps: list,
        status: key === "investigate" ? investigateStatus(list) : worstStatus(list.map((s) => s.status)),
        durationMs: spanMs(list),
      })),
  ];
}

export interface AlertGroup {
  alerts: Alert[];
  services: string[];
  /** Khoảng thời gian giữa alert đầu và alert cuối. */
  windowMs: number;
}

export function alertGroup(alerts: Alert[]): AlertGroup {
  const sorted = [...alerts].sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  return {
    alerts: sorted,
    services: [...new Set(sorted.flatMap((a) => (a.service ? [a.service] : [])))],
    windowMs: sorted.length ? Date.parse(sorted[sorted.length - 1].starts_at) - Date.parse(sorted[0].starts_at) : 0,
  };
}
