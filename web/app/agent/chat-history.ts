// Lịch sử chat trợ lý AI được lưu và phân quyền ở backend (G6-12).
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { ChatSessionDetail, ChatSessionSummary, ChatToolCall } from "@/lib/types";

export interface StoredMessage {
  role: "user" | "agent" | "error";
  text: string;
  at: string;
  toolCalls?: ChatToolCall[];
  partial?: boolean;
  costUsd?: number;
}

export interface Conversation {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages: StoredMessage[];
  turns: number;
  incidentId: string | null;
}

export const titleFrom = (messages: StoredMessage[]) => messages.find((m) => m.role === "user")?.text.trim().slice(0, 60) || "Cuộc trò chuyện mới";
export const toConversation = (id: string, messages: StoredMessage[], createdAt?: string): Conversation => {
  const first = messages[0]?.at ?? new Date().toISOString();
  return { id, title: titleFrom(messages), createdAt: createdAt ?? first, updatedAt: messages.at(-1)?.at ?? first, messages, turns: Math.ceil(messages.length / 2), incidentId: null };
};

/**
 * Chữ phụ của một dòng lịch sử (G7-04): đếm lượt hỏi. Danh sách từ server chưa tải tin nhắn (`messages` rỗng, chỉ có
 * `turns`), còn cuộc vừa hỏi ở máy có `messages` trước khi danh sách tải lại; lấy số lớn hơn. 0 lượt → null (ẩn).
 */
export function turnCountLabel(c: Pick<Conversation, "turns" | "messages">): string | null {
  const turns = Math.max(c.turns, c.messages.filter((m) => m.role === "user").length);
  return turns ? `${turns} lượt hỏi` : null;
}

const fromSummary =(s: ChatSessionSummary): Conversation => ({
  id: s.id, title: s.title, createdAt: s.created_at, updatedAt: s.updated_at,
  messages: [], turns: s.turns, incidentId: s.incident_id,
});

export async function loadConversations(incidentId?: string): Promise<Conversation[]> {
  if (USE_MOCKS) return mocks.chatHistory.sessions.map(fromSummary).filter((c) => incidentId === undefined || c.incidentId === incidentId);
  const all: Conversation[] = [];
  let cursor: string | undefined;
  do {
    const query = new URLSearchParams({ limit: "100" });
    if (cursor) query.set("cursor", cursor);
    const rows = await api<ChatSessionSummary[]>(`/chat/sessions?${query}`);
    all.push(...rows.map(fromSummary));
    cursor = rows.length === 100 ? rows.at(-1)?.id : undefined;
  } while (cursor);
  return all.filter((c) => incidentId === undefined || c.incidentId === incidentId);
}

export function conversationFromDetail(detail: ChatSessionDetail): Conversation {
  const messages = detail.turns.flatMap((turn): StoredMessage[] => [
    { role: "user", text: turn.question, at: turn.at },
    { role: "agent", text: turn.answer, at: turn.at, toolCalls: turn.tool_calls, partial: turn.partial, costUsd: turn.cost_usd },
  ]);
  return { ...fromSummary(detail.session), messages };
}

export async function loadConversation(id: string): Promise<Conversation> {
  if (USE_MOCKS) {
    if (id !== mocks.chatHistory.detail.session.id) throw new Error("Mock session not found");
    return conversationFromDetail(mocks.chatHistory.detail);
  }
  return conversationFromDetail(await api<ChatSessionDetail>(`/chat/sessions/${encodeURIComponent(id)}`));
}

export const deleteConversation = (id: string) => USE_MOCKS ? Promise.resolve() : api<void>(`/chat/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });

export function removeLegacyChatStorage(): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < window.localStorage.length; i++) {
      const key = window.localStorage.key(i);
      if (key?.startsWith("nicosight.agent-chats.v1.")) keys.push(key);
    }
    keys.forEach((key) => window.localStorage.removeItem(key));
  } catch { /* storage may be disabled */ }
}

export type HistoryGroup = { label: string; items: Conversation[] };
export function groupByDate(list: Conversation[], nowMs: number): HistoryGroup[] {
  const today = new Date(nowMs); today.setHours(0, 0, 0, 0);
  const groups: HistoryGroup[] = ["Hôm nay", "Hôm qua", "7 ngày qua", "Cũ hơn"].map((label) => ({ label, items: [] }));
  for (const c of list) {
    const days = Math.floor((today.getTime() - new Date(c.updatedAt).setHours(0, 0, 0, 0)) / 86_400_000);
    groups[days <= 0 ? 0 : days === 1 ? 1 : days < 7 ? 2 : 3].items.push(c);
  }
  return groups.filter((g) => g.items.length);
}
