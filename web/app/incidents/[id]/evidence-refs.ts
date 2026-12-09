// Hàm thuần cho id bằng chứng (G6-17 phần 4): tra id trong sổ đã kiểm (`rca.evidence`) hoặc sổ thay đổi
// (`rca.changes`, id c-N), tách id `[m-6]` / `[m-6, l-1]` trong chữ tự do của LLM, đọc `runs[0]` (type là unknown[]
// nên đọc phòng thủ), so thứ tự của agent với thứ tự thống kê. Không UI — có unit test (evidence-refs.test.ts).
import { UNCERTAIN_REASON_LABEL } from "@/components/incident-display";
import type { ChangeNote, ChangeRelation, Evidence, FaultType, RCAResult, RuledOut, UncertainReason } from "@/lib/types";

/** m metrics · l logs · t traces · g topology · c changes (khớp pattern của `Evidence.id` ở backend). */
const ID = "[mltgc]-\\d+";
const ID_GROUP = new RegExp(`\\[(${ID}(?:\\s*,\\s*${ID})*)\\]`, "g");

export type EvidenceRefTarget =
  | { kind: "evidence"; evidence: Evidence }
  | { kind: "change"; change: ChangeNote }
  | { kind: "missing" };

type RefSource = Pick<RCAResult, "evidence"> & Partial<Pick<RCAResult, "changes">>;

/** Id có trong sổ bằng chứng đã kiểm → evidence; c-N chỉ có trong `rca.changes` → thay đổi; còn lại → không có. */
export function resolveEvidenceRef(id: string, rca: RefSource | null | undefined): EvidenceRefTarget {
  const evidence = rca?.evidence.find((e) => e.id === id);
  if (evidence) return { kind: "evidence", evidence };
  const change = rca?.changes?.find((c) => c.evidence_id === id);
  if (change) return { kind: "change", change };
  return { kind: "missing" };
}

/** Mọi id bấm được của incident (chat: "Xem bằng chứng"). */
export function knownEvidenceIds(rca: RefSource | null | undefined): string[] {
  if (!rca) return [];
  return [...new Set([...rca.evidence.map((e) => e.id), ...(rca.changes ?? []).map((c) => c.evidence_id)])];
}

export type TextPart = { text: string } | { ids: string[] };

/** "lỗi [m-6, l-1] rồi [t-4]" → chữ / nhóm id xen kẽ; `[rb-02]` (runbook) giữ nguyên là chữ. */
export function splitEvidenceText(text: string): TextPart[] {
  const out: TextPart[] = [];
  let last = 0;
  for (const m of text.matchAll(ID_GROUP)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ text: text.slice(last, at) });
    out.push({ ids: m[1].split(",").map((s) => s.trim()) });
    last = at + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}

/**
 * Đoạn giải thích chính (summary, G7-01): trong câu chỉ giữ id có trong sổ (bấm được); id chưa xác minh bị bỏ khỏi
 * câu và gom vào `unverified` (theo thứ tự xuất hiện, không lặp) để hiện ở một dòng riêng. Nhóm id bị bỏ hết thì bỏ
 * luôn khoảng trắng đứng trước, tránh "tăng  rồi" hay "lỗi ." trong câu.
 */
export function partitionEvidenceText(
  text: string,
  rca: RefSource | null | undefined,
): { parts: TextPart[]; unverified: string[] } {
  const unverified: string[] = [];
  const kept = text.replace(new RegExp(`\\s*${ID_GROUP.source}`, "g"), (whole, group: string) => {
    const ids = group.split(",").map((s) => s.trim());
    const known = ids.filter((id) => resolveEvidenceRef(id, rca).kind !== "missing");
    for (const id of ids) if (!known.includes(id) && !unverified.includes(id)) unverified.push(id);
    if (!known.length) return "";
    const space = whole.slice(0, whole.indexOf("["));
    return `${space}[${known.join(", ")}]`;
  });
  return { parts: splitEvidenceText(kept), unverified };
}

// ---------------- runs[0] ----------------

/** Phần của `RunResult` (src/models/rca.py) mà UI dùng; trường thiếu / sai kiểu → rỗng, không đoán. */
export interface AgentRun {
  rootCause: string | null;
  faultType: FaultType | null;
  ranking: string[];
  evidenceIds: string[];
  ruledOut: RuledOut[];
  summary: string;
  tokens: number | null;
  iterations: number | null;
  toolCalls: number | null;
  costUsd: number | null;
}

const FAULTS: readonly FaultType[] = ["cpu", "mem", "disk", "delay", "loss", "socket", "pod_failure", "code"];
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown) => (typeof v === "string" && v.trim() ? v : null);
const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const strings = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

/** Lần chạy đầu của agent (`rca.runs[0]`); null khi không có (RCA cũ, replay, lỗi trước khi chạy). */
export function firstRun(rca: Pick<RCAResult, "runs"> | null | undefined): AgentRun | null {
  const r = rca?.runs?.[0];
  if (!isObj(r)) return null;
  const fault = str(r.fault_type);
  const ruledOut = Array.isArray(r.ruled_out)
    ? r.ruled_out.flatMap((x) =>
        isObj(x) && str(x.service) ? [{ service: x.service as string, reason: str(x.reason) ?? "", evidence_ids: strings(x.evidence_ids) }] : [],
      )
    : [];
  return {
    rootCause: str(r.root_cause),
    faultType: fault && (FAULTS as readonly string[]).includes(fault) ? (fault as FaultType) : null,
    ranking: strings(r.ranking),
    evidenceIds: strings(r.evidence_ids),
    ruledOut,
    summary: str(r.summary) ?? "",
    tokens: num(r.tokens),
    iterations: num(r.iterations),
    // Chưa có trong RunResult; đọc nếu backend thêm (tool_calls là số hoặc danh sách lời gọi).
    toolCalls: num(r.tool_calls) ?? (Array.isArray(r.tool_calls) ? r.tool_calls.length : null),
    costUsd: num(r.cost_usd),
  };
}

/** Lý do do Verifier / luật kết luận đặt (bác kết luận của agent), khác lỗi chạy (timeout, error…). */
const VERIFIER_REASONS: readonly UncertainReason[] = ["insufficient_sources", "path_invalid", "no_consensus"];

/**
 * Khi Không chắc: agent vẫn có thể đã nghiêng về một service (`runs[0].root_cause`, không có thì `ranking[0]`).
 * Trả câu "Agent nghiêng về X, Verifier không chấp nhận: …" thay cho "Agent không nêu". null khi kết luận đã được nhận
 * hoặc agent không nêu service nào.
 */
export function uncertainLean(
  rca: Pick<RCAResult, "confidence" | "root_cause" | "uncertain_reason" | "runs"> | null | undefined,
): { service: string; sentence: string } | null {
  if (!rca || (rca.confidence !== "uncertain" && rca.root_cause)) return null;
  const run = firstRun(rca);
  const service = run?.rootCause ?? run?.ranking[0] ?? null;
  if (!service) return null;
  const reason = rca.uncertain_reason;
  const label = reason ? UNCERTAIN_REASON_LABEL[reason] : "không rõ lý do";
  const sentence =
    reason && !VERIFIER_REASONS.includes(reason)
      ? `Agent nghiêng về ${service} nhưng không kết luận: ${label}`
      : `Agent nghiêng về ${service}, Verifier không chấp nhận: ${label}`;
  return { service, sentence };
}

// ---------------- Top-5: thứ tự agent, thay đổi ----------------

export interface AgentRank {
  /** Hạng trong `rca.ranking` (1 = đầu); null = agent không xếp service này. */
  rank: number | null;
  /** Hạng thống kê − hạng agent: > 0 agent đẩy lên, < 0 agent hạ xuống, 0 giữ nguyên. */
  shift: number | null;
}

export function agentRankFor(rca: Pick<RCAResult, "ranking">, service: string, statRank: number): AgentRank {
  const i = rca.ranking.indexOf(service);
  if (i < 0) return { rank: null, shift: null };
  return { rank: i + 1, shift: statRank - (i + 1) };
}

/** Agent kết luận một service KHÔNG có trong top-5 thống kê (backend không chặn trường hợp này). */
export function rootOutsideTop5(rca: Pick<RCAResult, "root_cause" | "top5"> | null | undefined): string | null {
  if (!rca?.root_cause || !rca.top5.length) return null;
  return rca.top5.some((s) => s.service === rca.root_cause) ? null : rca.root_cause;
}

export const CHANGE_RELATION_LABEL: Record<ChangeRelation, string> = {
  root_cause: "Trên service gốc",
  propagation_path: "Trên đường lan truyền",
  suspect: "Trên nghi phạm",
  not_involved: "Không liên quan",
  remediation: "Do khắc phục",
};

/** Thay đổi trong cửa sổ chẩn đoán theo service (thay đổi không gắn service bị bỏ qua ở bảng theo service). */
export function changesByService(rca: Partial<Pick<RCAResult, "changes">> | null | undefined): Map<string, ChangeNote[]> {
  const out = new Map<string, ChangeNote[]>();
  for (const c of rca?.changes ?? []) {
    if (!c.service) continue;
    out.set(c.service, [...(out.get(c.service) ?? []), c]);
  }
  return out;
}

/** Thay đổi trong `rca.changes` không có evidence `changes` tương ứng (vẫn cần card để id c-N bấm tới được). */
export function changesWithoutEvidence(rca: RefSource | null | undefined): ChangeNote[] {
  const ids = new Set(rca?.evidence.map((e) => e.id) ?? []);
  return (rca?.changes ?? []).filter((c) => !ids.has(c.evidence_id));
}

export const MODE_LABEL: Record<RCAResult["mode"], string> = {
  live: "Trực tiếp (cụm k3s)",
  replay: "Phát lại (RCAEval)",
};
