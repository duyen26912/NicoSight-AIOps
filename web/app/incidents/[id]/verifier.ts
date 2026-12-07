// Kết quả Verifier dạng hiển thị (G6-17, chủ đề B). Hai nguồn, một hình dạng:
// - `rca.verification` (GET /incidents/{id}): lưu có cấu trúc từ G6-17, của lần chẩn đoán mới nhất;
// - output của bước `grounding` trong trace (mọi lần chẩn đoán; bước cũ thiếu trường → null / "unknown").
// Thuần, không UI — có unit test.
import type { DroppedEvidence, PathEdge, Verification } from "@/lib/types";

type Obj = Record<string, unknown>;

const obj = (v: unknown): Obj => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Obj) : {});
const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

export type DropReasonView = DroppedEvidence["reason"] | "unknown";

export interface DroppedView {
  id: string;
  /** "unknown": bước grounding trước G6-17 chưa tách lý do (bịa hay ngoài cửa sổ). */
  reason: DropReasonView;
  scope: DroppedEvidence["scope"];
}

export type PathCheck = "valid" | "invalid" | "unchecked";

export interface VerifierView {
  grounded: string[];
  /** Số ID được giữ thật sự (output trace chỉ ghi 30 ID đầu). */
  groundedTotal: number;
  ruledOutGrounded: string[];
  dropped: DroppedView[];
  /** Nguồn được tính cho luật ≥ N nguồn; null = không rõ (dữ liệu trước G6-17). */
  sources: string[] | null;
  sourcesRequired: number;
  /** null = không rõ. */
  path: PathCheck | null;
  badEdges: PathEdge[];
  droppedRefs: string[];
  /** Kết quả luật nguồn / path (insufficient_sources | path_invalid); null = đạt hoặc không rõ. */
  ruleReason: string | null;
}

export function verifierFromRca(v: Verification): VerifierView {
  return {
    grounded: v.grounded_ids,
    groundedTotal: v.grounded_ids.length,
    ruledOutGrounded: v.ruled_out_grounded_ids,
    dropped: v.dropped,
    sources: v.sources_counted,
    sourcesRequired: v.sources_required,
    path: !v.path_checked ? "unchecked" : v.path_valid ? "valid" : "invalid",
    badEdges: v.bad_edges,
    droppedRefs: v.dropped_refs,
    ruleReason: v.rule_reason,
  };
}

/** Cạnh trong output trace: chuỗi "caller→callee" (graph.py) hoặc mảng [caller, callee]. */
export function parseEdge(e: unknown): PathEdge | null {
  const parts = Array.isArray(e) ? e : typeof e === "string" ? e.split(/\s*(?:→|->)\s*/) : [];
  return parts.length === 2 && typeof parts[0] === "string" && typeof parts[1] === "string" && parts[0] && parts[1]
    ? { caller: parts[0], callee: parts[1] }
    : null;
}

export function verifierFromStep(output: unknown): VerifierView {
  const out = obj(output);
  const reasons = obj(out.dropped_reasons);
  const hasReasons = "dropped_reasons" in out;
  const reasonOf = (id: string): DropReasonView => {
    const r = reasons[id];
    return r === "missing" || r === "out_of_window" ? r : hasReasons ? "missing" : "unknown";
  };
  const grounded = strings(out.grounded_ids);
  const badEdges = (Array.isArray(out.bad_edges) ? out.bad_edges : []).map(parseEdge).filter((e): e is PathEdge => e !== null);
  const checked = typeof out.path_checked === "boolean" ? out.path_checked : null;
  const valid = typeof out.path_valid === "boolean" ? out.path_valid : null;
  return {
    grounded,
    groundedTotal: Math.max(num(out.grounded) ?? 0, grounded.length),
    ruledOutGrounded: [],
    dropped: [
      ...strings(out.dropped_ids).map((id) => ({ id, reason: reasonOf(id), scope: "conclusion" as const })),
      ...strings(out.ruled_out_dropped_ids).map((id) => ({ id, reason: reasonOf(id), scope: "ruled_out" as const })),
    ],
    sources: Array.isArray(out.sources) ? strings(out.sources) : null,
    sourcesRequired: 2,
    path:
      checked === false ? "unchecked" : checked && valid !== null ? (valid ? "valid" : "invalid") : badEdges.length ? "invalid" : null,
    badEdges,
    droppedRefs: strings(out.dropped_refs),
    ruleReason: typeof out.rule_reason === "string" ? out.rule_reason : null,
  };
}

/** Nhóm ID bị bỏ theo phạm vi + lý do, giữ thứ tự; nhóm rỗng không có. */
export function droppedGroups(dropped: DroppedView[]): { scope: DroppedView["scope"]; reason: DropReasonView; ids: string[] }[] {
  const groups: { scope: DroppedView["scope"]; reason: DropReasonView; ids: string[] }[] = [];
  for (const scope of ["conclusion", "ruled_out"] as const) {
    for (const reason of ["missing", "out_of_window", "unknown"] as const) {
      const ids = dropped.filter((d) => d.scope === scope && d.reason === reason).map((d) => d.id);
      if (ids.length) groups.push({ scope, reason, ids: [...new Set(ids)] });
    }
  }
  return groups;
}
