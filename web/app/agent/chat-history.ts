// Lịch sử trò chuyện với AI Agent — LƯU TRÊN TRÌNH DUYỆT (localStorage), tách theo tài khoản.
// Backend không có API lịch sử: POST /chat chỉ nhận session_id, ngữ cảnh nằm trong MemorySaver của process agent
// (src/agents/chat_graph.py) và mất khi backend khởi động lại. Vì vậy:
//   - Ở đây chỉ lưu nội dung đã hiển thị để XEM LẠI; gửi tiếp vào cuộc cũ dùng lại session_id — agent nhớ ngữ cảnh chỉ
//     khi backend chưa khởi động lại.
//   - Giới hạn 30 cuộc × 200 tin để không phình localStorage; cuộc cũ nhất bị bỏ trước.
import type { ChatToolCall } from "@/lib/types";

export interface StoredMessage {
  role: "user" | "agent" | "error";
  text: string;
  at: string; // ISO
  toolCalls?: ChatToolCall[];
  partial?: boolean;
  costUsd?: number;
}

export interface Conversation {
  /** = session_id gửi backend. */
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages: StoredMessage[];
}

export const MAX_CONVERSATIONS = 30;
export const MAX_MESSAGES = 200;
const TITLE_MAX = 60;
const PREFIX = "nicosight.agent-chats.v1";

export const storageKey = (username: string | null | undefined) => `${PREFIX}.${username || "anon"}`;

/** Tiêu đề = câu hỏi đầu tiên của người dùng (rút gọn). */
export function titleFrom(messages: StoredMessage[]): string {
  const first = messages.find((m) => m.role === "user")?.text.replace(/\s+/g, " ").trim() ?? "";
  if (!first) return "Cuộc trò chuyện mới";
  return first.length > TITLE_MAX ? `${first.slice(0, TITLE_MAX - 1)}…` : first;
}

const isMessage = (m: unknown): m is StoredMessage =>
  !!m &&
  typeof m === "object" &&
  ["user", "agent", "error"].includes((m as StoredMessage).role) &&
  typeof (m as StoredMessage).text === "string" &&
  typeof (m as StoredMessage).at === "string";

const isToolCall = (t: unknown): t is ChatToolCall =>
  !!t && typeof t === "object" && typeof (t as ChatToolCall).name === "string" && typeof (t as ChatToolCall).ok === "boolean";

/** Chỉ giữ trường đang dùng và đúng kiểu (bản lưu cũ còn `analysis` / `needsApproval` từ thời có phê duyệt). */
function cleanMessage({ role, text, at, toolCalls, partial, costUsd }: StoredMessage): StoredMessage {
  const m: StoredMessage = { role, text, at };
  if (Array.isArray(toolCalls)) m.toolCalls = toolCalls.filter(isToolCall);
  if (partial === true) m.partial = true;
  if (typeof costUsd === "number") m.costUsd = costUsd;
  return m;
}

const isConversation = (c: unknown): c is Conversation =>
  !!c &&
  typeof c === "object" &&
  typeof (c as Conversation).id === "string" &&
  typeof (c as Conversation).updatedAt === "string" &&
  Array.isArray((c as Conversation).messages);

const byNewest = (a: Conversation, b: Conversation) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt);

/** Đọc và kiểm dữ liệu (bỏ bản ghi hỏng), mới nhất trước. */
export function parseConversations(raw: string | null): Conversation[] {
  if (!raw) return [];
  try {
    const data: unknown = JSON.parse(raw);
    if (!Array.isArray(data)) return [];
    return data
      .filter(isConversation)
      .map((c) => ({ ...c, title: typeof c.title === "string" ? c.title : titleFrom(c.messages), messages: c.messages.filter(isMessage).map(cleanMessage) }))
      .filter((c) => c.messages.length > 0)
      .sort(byNewest);
  } catch {
    return [];
  }
}

/** Thêm / thay một cuộc (theo id), cắt giới hạn, mới nhất trước. */
export function upsertConversation(list: Conversation[], conv: Conversation): Conversation[] {
  const trimmed = { ...conv, messages: conv.messages.slice(-MAX_MESSAGES) };
  return [trimmed, ...list.filter((c) => c.id !== conv.id)].sort(byNewest).slice(0, MAX_CONVERSATIONS);
}

export function removeConversation(list: Conversation[], id: string): Conversation[] {
  return list.filter((c) => c.id !== id);
}

/** Tạo bản ghi từ các tin đang hiển thị. */
export function toConversation(id: string, messages: StoredMessage[], createdAt?: string): Conversation {
  const first = messages[0]?.at ?? new Date().toISOString();
  return {
    id,
    title: titleFrom(messages),
    createdAt: createdAt ?? first,
    updatedAt: messages[messages.length - 1]?.at ?? first,
    messages,
  };
}

export type HistoryGroup = { label: string; items: Conversation[] };

/** Nhóm theo ngày cập nhật (giờ máy người dùng): Hôm nay · Hôm qua · 7 ngày qua · Cũ hơn. */
export function groupByDate(list: Conversation[], nowMs: number): HistoryGroup[] {
  const today = new Date(nowMs);
  today.setHours(0, 0, 0, 0);
  const t0 = today.getTime();
  const DAY = 86_400_000;
  const groups: HistoryGroup[] = [
    { label: "Hôm nay", items: [] },
    { label: "Hôm qua", items: [] },
    { label: "7 ngày qua", items: [] },
    { label: "Cũ hơn", items: [] },
  ];
  for (const c of list) {
    const t = Date.parse(c.updatedAt);
    const i = t >= t0 ? 0 : t >= t0 - DAY ? 1 : t >= t0 - 7 * DAY ? 2 : 3;
    groups[i].items.push(c);
  }
  return groups.filter((g) => g.items.length);
}

// ---- localStorage (bỏ qua lỗi: chặn storage / hết dung lượng → lịch sử chỉ sống trong trang) ----

export function loadConversations(key: string): Conversation[] {
  try {
    return parseConversations(window.localStorage.getItem(key));
  } catch {
    return [];
  }
}

export function saveConversations(key: string, list: Conversation[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(list));
  } catch {
    // hết dung lượng / bị chặn
  }
}

export function clearConversations(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // bỏ qua
  }
}
