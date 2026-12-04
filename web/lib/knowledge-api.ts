// Gọi API trang Memory (G4-15) — backend G4-14, src/api/knowledge.py:
//   GET /knowledge/summary · GET /knowledge/rejections · GET /knowledge/runbooks[/{id}] (SRE và Team Lead đọc được),
//   POST /knowledge/rejections/{id}/retract (chỉ Team Lead; SRE → 403 ROLE_FORBIDDEN, đã thu hồi → 409).
// NEXT_PUBLIC_USE_MOCKS=1 → đọc mock sinh từ model backend (web/lib/mocks/knowledge.*.json); thu hồi sửa bản sao trong bộ nhớ.
import { api, ApiError } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import { mockPostMortemItems } from "@/app/incidents/[id]/mock-backend";
import type {
  KnowledgeSummary,
  PostMortemMemoryItem,
  PostMortemMemoryPage,
  RejectionMemoryItem,
  RejectionPage,
  RunbookDetail,
  RunbookSummary,
  User,
} from "@/lib/types";

const enc = encodeURIComponent;

/** Backend giới hạn `limit` ≤ 100 mỗi trang. Kho lý do reject nhỏ → tải hết rồi lọc ở client (giống Audit, MVP-11). */
const REJECTION_PAGE = 100;
/** Trần an toàn: không tải quá ngần này bản ghi trong một lượt. */
export const REJECTION_MAX = 1000;

export const MIN_RETRACT_REASON = 3;
export const MAX_RETRACT_REASON = 1000;

// ---------- mock ----------

let mockRejections: RejectionMemoryItem[] | null = null;
function mockStore(): RejectionMemoryItem[] {
  mockRejections ??= structuredClone(mocks.knowledge.rejections.items);
  return mockRejections;
}

function mockSummary(): KnowledgeSummary {
  const s = structuredClone(mocks.knowledge.summary);
  const items = mockStore();
  s.rejections_active = items.filter((r) => r.status === "active").length;
  s.rejections_retracted = items.filter((r) => r.status === "retracted").length;
  const postmortems = mockPostMortemItems();
  s.postmortems_saved = postmortems.length;
  s.postmortems_in_memory = postmortems.filter((pm) => pm.in_memory).length;
  return s;
}

/** Mock chỉ có nội dung rb-02; runbook khác dựng từ bản tóm tắt (mục chưa có nội dung). */
function mockRunbook(id: string): RunbookDetail {
  const full = mocks.knowledge.runbookById[id];
  if (full) return structuredClone(full);
  const s = mocks.knowledge.runbooks.find((r) => r.id === id);
  if (!s) throw new ApiError(404, "NOT_FOUND", "Runbook không tồn tại");
  return {
    ...structuredClone(s),
    intro: "",
    sections: s.sections.map((x) => ({ ...x, body: "_Dữ liệu mock chỉ có nội dung của rb-02-memory-oom._" })),
    markdown: "",
  };
}

function mockRetract(id: string, user: User | null, reason: string): RejectionMemoryItem {
  if (!user) throw new ApiError(401, "UNAUTHENTICATED", "Chưa đăng nhập");
  if (user.role !== "lead") throw new ApiError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được thu hồi lý do reject");
  const text = reason.trim();
  if (text.length < MIN_RETRACT_REASON || text.length > MAX_RETRACT_REASON) {
    throw new ApiError(422, "VALIDATION_ERROR", `Lý do thu hồi cần ${MIN_RETRACT_REASON}–${MAX_RETRACT_REASON} ký tự`);
  }
  const item = mockStore().find((r) => r.id === id);
  if (!item) throw new ApiError(404, "NOT_FOUND", "Lý do reject không tồn tại");
  if (item.status === "retracted") throw new ApiError(409, "ALREADY_RETRACTED", "Lý do này đã được thu hồi trước đó");
  item.status = "retracted";
  item.retraction = { retracted_by: user.username, retracted_at: new Date().toISOString(), reason: text };
  return structuredClone(item);
}

/** Chạy hàm mock như lời gọi bất đồng bộ (lỗi thành Promise bị reject giống fetch thật). */
async function mock<T>(fn: () => T): Promise<T> {
  return fn();
}

// ---------- API ----------

export function getKnowledgeSummary(): Promise<KnowledgeSummary> {
  if (USE_MOCKS) return mock(mockSummary);
  return api<KnowledgeSummary>("/knowledge/summary");
}

/** Mọi lý do reject (còn hiệu lực + đã thu hồi), mới nhất trước; tải từng trang 100 tới hết hoặc tới REJECTION_MAX. */
export async function getAllRejections(): Promise<RejectionMemoryItem[]> {
  if (USE_MOCKS) return mock(() => structuredClone(mockStore()));
  const items: RejectionMemoryItem[] = [];
  for (let offset = 0; offset < REJECTION_MAX; offset += REJECTION_PAGE) {
    const page = await api<RejectionPage>(`/knowledge/rejections?limit=${REJECTION_PAGE}&offset=${offset}`);
    items.push(...page.items);
    if (page.items.length < REJECTION_PAGE || items.length >= page.total) break;
  }
  return items;
}

/** Tải cả bản đang dùng và bản không dùng để lọc theo mọi service đã xác nhận. */
export async function getAllPostMortems(): Promise<PostMortemMemoryItem[]> {
  if (USE_MOCKS) return mock(mockPostMortemItems);
  const items = new Map<string, PostMortemMemoryItem>();
  const limit = 100;
  for (let offset = 0; ; offset += limit) {
    const page = await api<PostMortemMemoryPage>(`/knowledge/postmortems?limit=${limit}&offset=${offset}`);
    for (const item of page.items) if (!items.has(item.id)) items.set(item.id, item);
    if (page.items.length < limit || offset + page.items.length >= page.total) break;
  }
  return [...items.values()];
}

export function getRunbooks(): Promise<RunbookSummary[]> {
  if (USE_MOCKS) return mock(() => structuredClone(mocks.knowledge.runbooks));
  return api<RunbookSummary[]>("/knowledge/runbooks");
}

/** Nhận cả ID citation "rb-02-memory-oom#phan-biet": bỏ phần sau "#" (G4-13 mở runbook từ citation). */
export function getRunbook(idOrCitation: string): Promise<RunbookDetail> {
  const id = idOrCitation.split("#")[0];
  if (USE_MOCKS) return mock(() => mockRunbook(id));
  return api<RunbookDetail>(`/knowledge/runbooks/${enc(id)}`);
}

/**
 * Team Lead thu hồi lý do reject: bản ghi không bị xoá, chỉ đánh dấu `retracted`, agent không dùng nữa.
 * Luôn gọi API cả khi giao diện đã ẩn nút (AGENTS.md): backend là nơi chặn SRE (403).
 * `user` chỉ dùng ở chế độ mock để giả lập kiểm vai trò của backend.
 */
export function retractRejection(id: string, reason: string, user: User | null): Promise<RejectionMemoryItem> {
  if (USE_MOCKS) return mock(() => mockRetract(id, user, reason));
  return api<RejectionMemoryItem>(`/knowledge/rejections/${enc(id)}/retract`, {
    method: "POST",
    body: JSON.stringify({ reason: reason.trim() }),
  });
}
