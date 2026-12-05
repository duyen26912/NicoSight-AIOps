// Tải đề xuất cho trang Phê duyệt (G5-41). GET /audit → mã đề xuất; GET /proposals/{id} → nội dung hiện tại.
// KHÔNG gọi GET /incidents/{id} để gom đề xuất: endpoint đó ghi "incident.view" vào audit, mở trang Phê duyệt sẽ
// thành "đã xem" hàng loạt incident.
import { AUDIT_LIMIT, getAuditLog } from "@/app/audit/audit-api";
import { mockGetIncident } from "@/app/incidents/[id]/mock-backend";
import { listIncidents } from "@/app/incidents/list-api";
import { api, ApiError } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import type { Incident, Proposal, ProposalStatus } from "@/lib/types";

import { proposalRefs } from "./data";

/** Số GET /proposals/{id} chạy cùng lúc. */
const CONCURRENCY = 6;

/** Trạng thái không tự đổi nữa: chỉ đọc lại khi audit có bản ghi mới (vd. gửi duyệt lại đề xuất đã hết hạn). */
const SETTLED: readonly ProposalStatus[] = ["executed", "rejected", "rolled_back", "escalated", "expired"];

export interface CachedProposal {
  version: number;
  /** null = backend không còn đề xuất này (404, vd. chạy không DB rồi khởi động lại). */
  proposal: Proposal | null;
}

export interface ApprovalData {
  incidents: Incident[];
  proposals: Proposal[];
  /** Số đề xuất không tải được ở lượt này (dòng cũ, nếu có, vẫn giữ). */
  failed: number;
  /** Audit trả đủ giới hạn: đề xuất cũ hơn có thể không có trong danh sách. */
  truncated: boolean;
}

export async function loadApprovals(cache: Map<string, CachedProposal>): Promise<ApprovalData> {
  if (USE_MOCKS) {
    const incidents = await listIncidents();
    return { incidents, proposals: incidents.flatMap((i) => mockGetIncident(i.id).proposals), failed: 0, truncated: false };
  }

  const [incidents, audit] = await Promise.all([listIncidents(), getAuditLog(AUDIT_LIMIT)]);
  const refs = proposalRefs(audit.items);
  const queue = [...refs].filter(([id, version]) => {
    const hit = cache.get(id);
    return !hit || hit.version !== version || (hit.proposal !== null && !SETTLED.includes(hit.proposal.status));
  });

  let failed = 0;
  const worker = async () => {
    for (let next = queue.shift(); next; next = queue.shift()) {
      const [id, version] = next;
      try {
        cache.set(id, { version, proposal: await api<Proposal>(`/proposals/${encodeURIComponent(id)}`) });
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) throw e;
        if (e instanceof ApiError && e.status === 404) cache.set(id, { version, proposal: null });
        else failed += 1;
      }
    }
  };
  await Promise.all(Array.from({ length: CONCURRENCY }, worker));

  const proposals = [...refs.keys()].flatMap((id) => cache.get(id)?.proposal ?? []);
  return { incidents, proposals, failed, truncated: audit.items.length >= AUDIT_LIMIT };
}
