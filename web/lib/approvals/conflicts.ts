// Đề xuất trùng / xung đột (spec §5.3, FE-ONLY). Khoá = namespace + "/" + target, so khớp CHÍNH XÁC (phân biệt hoa
// thường, không trim): backend đã ép target là tên Deployment DNS-1123 và executor truyền thẳng giá trị đó vào K8s API.
// Không bao giờ đọc chữ tự do (describeAction, rationale, message, root_cause, services, blast_radius, evidence, …).
//
// Chỉ mang tính thông tin: Badge + Tooltip, KHÔNG khoá nút Accept (backend không có luật này — B8).
// P1-PR2: tập so sánh = đề xuất của incident đang xem. P2 (useApprovals) sẽ truyền tập của MỌI incident (D13).
import type { Proposal } from "@/lib/types";

export type ConflictKind = "duplicate" | "conflict";

export interface ProposalConflict {
  kind: ConflictKind;
  other: Proposal;
}

export function proposalKey(p: Pick<Proposal, "namespace" | "target">): string {
  return `${p.namespace}/${p.target}`;
}

/** Đề xuất pending còn hạn (expires_at > nowMs; không có expires_at thì vẫn tính). */
function isLivePending(p: Proposal, nowMs: number): boolean {
  if (p.status !== "pending") return false;
  const exp = p.expires_at ? Date.parse(p.expires_at) : NaN;
  return Number.isNaN(exp) || exp > nowMs;
}

/**
 * Với mỗi đề xuất pending còn hạn: danh sách đề xuất pending khác cùng khoá. Trùng (duplicate) khi cùng action và cùng
 * replicas (null == null), cùng pod (delete_pod) và cùng revision đích (rollout_undo); còn lại là xung đột (vd. restart vs scale, scale→2 vs scale→3).
 */
export function findConflicts(proposals: Proposal[], nowMs: number): Map<string, ProposalConflict[]> {
  const live = proposals.filter((p) => isLivePending(p, nowMs));
  const out = new Map<string, ProposalConflict[]>();
  for (const a of live) {
    for (const b of live) {
      if (a.id === b.id || proposalKey(a) !== proposalKey(b)) continue;
      const same = a.action === b.action && (a.replicas ?? null) === (b.replicas ?? null) && (a.pod ?? null) === (b.pod ?? null) &&
        (a.revision ?? null) === (b.revision ?? null);
      const kind: ConflictKind = same ? "duplicate" : "conflict";
      out.set(a.id, [...(out.get(a.id) ?? []), { kind, other: b }]);
    }
  }
  return out;
}

/** Đề xuất đang thực thi (executing) cùng khoá — cảnh báo "đang có thay đổi trên cùng Deployment" (best-effort). */
export function inFlightFor(p: Proposal, proposals: Proposal[]): Proposal[] {
  return proposals.filter((o) => o.id !== p.id && o.status === "executing" && proposalKey(o) === proposalKey(p));
}
