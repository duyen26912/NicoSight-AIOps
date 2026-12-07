// Tải đề xuất cho trang Phê duyệt (G5-41): GET /proposals (mọi đề xuất đã gửi duyệt, đọc thẳng kho đề xuất, backend
// chạy luật hết hạn trước khi trả) + GET /incidents để ghép mức độ / service. Hai request mỗi lượt, không phụ thuộc
// audit. Trước đây mã đề xuất suy từ 1000 bản ghi audit mới nhất rồi gọi GET /proposals/{id} từng cái: audit nhiều
// "incident.view" thì đề xuất cũ (kể cả đang chờ duyệt) rơi khỏi danh sách.
// KHÔNG gọi GET /incidents/{id}: endpoint đó ghi "incident.view" vào audit, mở trang Phê duyệt sẽ thành "đã xem"
// hàng loạt incident.
import { mockGetIncident } from "@/app/incidents/[id]/mock-backend";
import { listIncidents } from "@/app/incidents/list-api";
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import type { Incident, Proposal } from "@/lib/types";

/** Giới hạn của backend (GET /proposals?limit, tối đa 1000). */
export const PROPOSALS_LIMIT = 1000;

export interface ApprovalData {
  incidents: Incident[];
  proposals: Proposal[];
  /** Backend trả đủ giới hạn: đề xuất cũ hơn không có trong danh sách. */
  truncated: boolean;
}

export async function loadApprovals(): Promise<ApprovalData> {
  if (USE_MOCKS) {
    const incidents = await listIncidents();
    return { incidents, proposals: incidents.flatMap((i) => mockGetIncident(i.id).proposals), truncated: false };
  }
  const [incidents, proposals] = await Promise.all([
    listIncidents(),
    api<Proposal[]>(`/proposals?limit=${PROPOSALS_LIMIT}`),
  ]);
  return { incidents, proposals, truncated: proposals.length >= PROPOSALS_LIMIT };
}
