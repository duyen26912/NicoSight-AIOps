// G6-17 phần 3: số liệu người duyệt cần thấy cùng thời điểm và nguồn của nó (dry-run, blast radius, replica, căn cứ,
// lý do recheck). Hàm thuần, dùng chung cho tab Đề xuất (proposal-panel.tsx) và chế độ NicoSight (progress-panel.tsx).
import { formatDateTime, relativeTime } from "@/components/incident-display";
import type { CheckOutcome, DryRunResult, Proposal, RCAResult } from "@/lib/types";

/** "N → M" của scale: trước khi chạy dùng số đọc lúc tạo (`current_replicas`), sau khi chạy dùng `previous_replicas`. */
export function replicaChange(p: Proposal): { from: number | null; to: number | null; measured: "executed" | "created" | null } {
  if (p.previous_replicas != null) return { from: p.previous_replicas, to: p.replicas ?? null, measured: "executed" };
  if (p.current_replicas != null) return { from: p.current_replicas, to: p.replicas ?? null, measured: "created" };
  return { from: null, to: p.replicas ?? null, measured: null };
}

/** "kiểm lại lúc duyệt · 2 phút trước" / "lúc tạo đề xuất · …"; null nếu đề xuất cũ không ghi thời điểm. */
export function dryRunWhen(dry: DryRunResult | null | undefined, nowMs: number): string | null {
  if (!dry?.at) return null;
  const phase = dry.phase === "recheck" ? "kiểm lại lúc duyệt" : "lúc tạo đề xuất";
  return `${phase} · ${relativeTime(dry.at, nowMs)} (${formatDateTime(dry.at)})`;
}

/** Thời điểm tính blast radius; null nếu không có. */
export function computedWhen(at: string | null | undefined, nowMs: number): string | null {
  return at ? `tính ${relativeTime(at, nowMs)} (${formatDateTime(at)})` : null;
}

export const CHECK_OUTCOME_LABEL: Record<CheckOutcome, string> = {
  pass: "đạt",
  fail: "không đạt",
  not_run: "không chạy (bước trước đã chặn)",
};

/** Lý do recheck chặn (G6-17 lưu trên đề xuất); null nếu đạt hoặc đề xuất cũ không có. */
export function recheckReason(p: Proposal): string | null {
  const r = p.recheck;
  if (!r || (r.policy === "pass" && r.dry_run === "pass")) return null;
  return r.reason?.trim() || null;
}

/** Đề xuất sinh từ một lần chẩn đoán cũ hơn kết quả RCA đang hiện (chẩn đoán lại dùng lại đề xuất còn sống). */
export function staleDiagnosis(p: Proposal, rca: RCAResult | null | undefined): { proposalAt: string; rcaAt: string } | null {
  const a = p.diagnosed_at;
  const b = rca?.finished_at;
  if (!a || !b) return null;
  return Math.abs(Date.parse(a) - Date.parse(b)) > 1000 ? { proposalAt: a, rcaAt: b } : null;
}

/** Lệnh gần đúng của rollout_undo: hệ thống không chạy `kubectl rollout undo` mà JSON patch có op `test` khoá revision. */
export function undoCommandNote(p: Proposal): string | null {
  if (p.action !== "rollout_undo") return null;
  return `Lệnh gần đúng. Hệ thống chạy JSON patch có kiểm revision ${p.from_revision ?? "?"} (đã có thay đổi khác thì từ chối), không phải kubectl rollout undo.`;
}

/**
 * G6-17: đề xuất xoá pod dừng vì pod đã chốt không còn (Deployment đã tạo pod khác). Gợi ý bước tiếp; null nếu không phải
 * trường hợp này. Dựa vào `dry_run.code` do backend gán, không đoán theo chữ.
 */
export function podGoneHint(p: Proposal): { title: string; next: string } | null {
  if (p.status !== "escalated" || p.action !== "delete_pod") return null;
  const code = p.dry_run?.code;
  if (code !== "pod_gone" && code !== "pod_replaced") return null;
  return {
    title:
      code === "pod_gone"
        ? `Pod ${p.pod ?? "đã chọn"} không còn: Deployment đã xoá / thay pod này trước khi kịp chạy.`
        : `Pod ${p.pod ?? "đã chọn"} đã bị thay bằng pod mới trùng tên.`,
    next: "Không có gì bị xoá. Pod mới thường đã chạy lại sạch: xem triệu chứng (dòng trước → sau, alert) còn không; nếu còn, tạo đề xuất mới, hệ thống sẽ chọn pod hiện tại.",
  };
}
