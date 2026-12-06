// Gọi API cho màn chi tiết incident (MVP-12): GET /incidents/{id} và các thao tác đề xuất của MVP-06
// (src/api/proposals.py). Mọi endpoint đề xuất trả nguyên `Proposal`; lỗi 403 / 409 / 410 / 422 mang lý do trong `message`.
// NEXT_PUBLIC_USE_MOCKS=1 → `mock-backend.ts`.
import { api, ApiError } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import type {
  AgentTrace,
  AuditLog,
  CommanderRequest,
  Incident,
  IncidentContext,
  IncidentDetail,
  PostMortem,
  PostMortemUpdate,
  Proposal,
  ProposalCreate,
  ReviewRequest,
} from "@/lib/types";

import {
  mockApproveProposal,
  mockCreateProposal,
  mockGetIncident,
  mockGetIncidentAudit,
  mockGetIncidentContext,
  mockGetIncidentTrace,
  mockGetPostMortem,
  mockRejectProposal,
  mockReviewPostMortem,
  mockSavePostMortem,
  mockSetCommander,
  mockSubmitProposal,
} from "./mock-backend";

/** Chuẩn hoá mọi lỗi về ApiError; fetch ném TypeError khi không tới được backend → status 0. */
export function toApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  if (e instanceof TypeError) return new ApiError(0, "NETWORK_ERROR", "Không kết nối được backend");
  return new ApiError(0, "UNKNOWN", e instanceof Error ? e.message : String(e));
}

/** Chế độ mock: chạy hàm giả như lời gọi bất đồng bộ (lỗi thành Promise bị reject giống fetch thật). */
async function mock<T>(fn: () => T): Promise<T> {
  return fn();
}

const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

const enc = encodeURIComponent;

/** GET /incidents/{id} — kèm alert đã gom, `rca` (MVP-04), `proposals` mới nhất trước (MVP-06). */
export function getIncident(id: string): Promise<IncidentDetail> {
  if (USE_MOCKS) return mock(() => mockGetIncident(id));
  return api<IncidentDetail>(`/incidents/${enc(id)}`);
}

/** GET /incidents/{id}/context (G5-22): ảnh hưởng, thay đổi gần đây, độ phủ — backend dựng bằng code, cache 20 s. */
export function getIncidentContext(id: string): Promise<IncidentContext> {
  if (USE_MOCKS) return mock(() => mockGetIncidentContext(id));
  return api<IncidentContext>(`/incidents/${enc(id)}/context`);
}

/** GET /incidents/{id}/trace (G5-30): các bước của một lần chẩn đoán; bỏ `generation` = lần mới nhất. */
export function getIncidentTrace(id: string, generation?: number): Promise<AgentTrace> {
  if (USE_MOCKS) return mock(() => mockGetIncidentTrace(id, generation));
  const query = generation === undefined ? "" : `?generation=${generation}`;
  return api<AgentTrace>(`/incidents/${enc(id)}/trace${query}`);
}

/** POST /incidents/{id}/commander (G5-21): nhận / chuyển Incident Commander. Trả incident sau thao tác. */
export function setCommander(incidentId: string, body: CommanderRequest): Promise<Incident> {
  if (USE_MOCKS) return mock(() => mockSetCommander(incidentId, body));
  return post<Incident>(`/incidents/${enc(incidentId)}/commander`, body);
}

/** SRE tự tạo đề xuất → `draft` kèm dry-run + rollback. */
export function createProposal(incidentId: string, body: ProposalCreate): Promise<Proposal> {
  if (USE_MOCKS) return mock(() => mockCreateProposal(incidentId, body));
  return post<Proposal>(`/incidents/${enc(incidentId)}/proposals`, body);
}

/** SRE gửi duyệt: draft / expired → pending, người gọi thành requester, hết hạn sau 15 phút. Chỉ Incident Commander gửi
 *  được (403 NOT_COMMANDER); incident chưa có IC thì người gửi tự thành IC (G5-21). */
export function submitProposal(id: string): Promise<Proposal> {
  if (USE_MOCKS) return mock(() => mockSubmitProposal(id));
  return post<Proposal>(`/proposals/${enc(id)}/submit`);
}

/** Accept — Team Lead ≠ requester. Trả `executing`; kết quả cuối (executed / rolled_back / escalated) qua GET. */
export function approveProposal(id: string, comment?: string | null): Promise<Proposal> {
  if (USE_MOCKS) return mock(() => mockApproveProposal(id, comment));
  return post<Proposal>(`/proposals/${enc(id)}/approve`, comment ? { comment } : {});
}

/** Cancel — Team Lead từ chối, `reason` bắt buộc (≥ 3 ký tự). pending → rejected. */
export function rejectProposal(id: string, reason: string): Promise<Proposal> {
  if (USE_MOCKS) return mock(() => mockRejectProposal(id, reason));
  return post<Proposal>(`/proposals/${enc(id)}/reject`, { reason });
}

/** GET /incidents/{id}/postmortem (G5-03) — 409 INCIDENT_NOT_ENDED khi incident chưa kết thúc. */
export function getPostMortem(incidentId: string): Promise<PostMortem> {
  if (USE_MOCKS) return mock(() => mockGetPostMortem(incidentId));
  return api<PostMortem>(`/incidents/${enc(incidentId)}/postmortem`);
}

/** PUT /incidents/{id}/postmortem — chỉ SRE; base_revision lệch → 409 POSTMORTEM_CONFLICT. */
export function savePostMortem(incidentId: string, body: PostMortemUpdate): Promise<PostMortem> {
  if (USE_MOCKS) return mock(() => mockSavePostMortem(incidentId, body));
  return api<PostMortem>(`/incidents/${enc(incidentId)}/postmortem`, { method: "PUT", body: JSON.stringify(body) });
}

/** POST /incidents/{id}/postmortem/review (G6-9) — chỉ Team Lead: đóng / trả lại / mở lại. `revision` = revision đang
 *  xem; lệch → 409 REVIEW_CONFLICT. Lỗi khác: 409 INCIDENT_NOT_RESOLVED / POSTMORTEM_NOT_SAVED / INVALID_REVIEW_TRANSITION. */
export function reviewPostMortem(incidentId: string, body: ReviewRequest): Promise<PostMortem> {
  if (USE_MOCKS) return mock(() => mockReviewPostMortem(incidentId, body));
  return post<PostMortem>(`/incidents/${enc(incidentId)}/postmortem/review`, body);
}

/** GET /audit?incident_id= (G5-04): ai xem, gửi duyệt, duyệt / từ chối, hệ thống thực thi, kể cả lần bị chặn. */
export function getIncidentAudit(incidentId: string, limit = 200): Promise<AuditLog> {
  if (USE_MOCKS) return mock(() => mockGetIncidentAudit(incidentId));
  return api<AuditLog>(`/audit?incident_id=${enc(incidentId)}&limit=${limit}`);
}
