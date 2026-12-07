// G6-17 (F): ảnh chụp nguồn lưu trong `ev.ref` lúc chẩn đoán (src/agents/collect.py `_pod_snapshot`, `_log_snapshot`).
// Pod thường đã bị xoá / thay và log không còn khi xem lại incident → drawer hiện bản đã lưu thay vì chỉ có lệnh kubectl.
import type { Evidence } from "@/lib/types";

export interface PodSnapshot {
  phase: string | null;
  ready: boolean | null;
  restarts: number | null;
  waiting_reason: string | null;
  last_terminated_reason: string | null;
  last_terminated_at: string | null;
  created_at: string | null;
  started_at: string | null;
}

export interface LogSnapshotLine {
  at: string | null;
  pod: string;
  previous: boolean;
  line: string;
}

/** Khoá ref chỉ để hiện ở mục ảnh chụp, không in thô ở dòng metadata / "Tham chiếu dữ liệu". */
export const SNAPSHOT_REF_KEYS = new Set(["snapshot", "lines", "scanned", "since"]);

const obj = (v: unknown): Record<string, unknown> | null => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null);
const strOrNull = (v: unknown) => (typeof v === "string" && v ? v : null);

export function podSnapshot(ev: Pick<Evidence, "ref">): PodSnapshot | null {
  const s = obj(ev.ref?.snapshot);
  if (!s) return null;
  return {
    phase: strOrNull(s.phase),
    ready: typeof s.ready === "boolean" ? s.ready : null,
    restarts: typeof s.restarts === "number" ? s.restarts : null,
    waiting_reason: strOrNull(s.waiting_reason),
    last_terminated_reason: strOrNull(s.last_terminated_reason),
    last_terminated_at: strOrNull(s.last_terminated_at),
    created_at: strOrNull(s.created_at),
    started_at: strOrNull(s.started_at),
  };
}

export function logSnapshot(ev: Pick<Evidence, "ref">): { lines: LogSnapshotLine[]; scanned: number | null; since: string | null } | null {
  const raw = ev.ref?.lines;
  if (!Array.isArray(raw) || !raw.length) return null;
  const lines = raw
    .map(obj)
    .filter((x): x is Record<string, unknown> => x !== null && typeof x.line === "string")
    .map((x) => ({ at: strOrNull(x.at), pod: strOrNull(x.pod) ?? "?", previous: x.previous === true, line: x.line as string }));
  if (!lines.length) return null;
  return { lines, scanned: typeof ev.ref.scanned === "number" ? ev.ref.scanned : null, since: strOrNull(ev.ref.since) };
}
