import { afterEach, describe, expect, it, vi } from "vitest";

import { conversationFromDetail, deleteConversation, groupByDate, loadConversation, loadConversations, turnCountLabel } from "./chat-history";

const session = (id: string) => ({ id, title: `Question ${id}`, incident_id: null, created_at: "2026-11-26T01:00:00Z", updated_at: "2026-11-26T02:00:00Z", turns: 1 });
afterEach(() => vi.unstubAllGlobals());

describe("backend chat history", () => {
  it("maps persisted turns into the messages used by the chat view", () => {
    const conversation = conversationFromDetail({
      session: { id: "a".repeat(32), title: "Vì sao service lỗi?", incident_id: null, created_at: "2026-11-26T01:00:00Z", updated_at: "2026-11-26T02:00:00Z", turns: 1 },
      turns: [{ seq: 1, question: "Vì sao service lỗi?", answer: "Do bộ nhớ.", tool_calls: [], partial: false, cost_usd: 0.01, at: "2026-11-26T02:00:00Z" }],
    });
    expect(conversation.messages.map((m) => [m.role, m.text])).toEqual([["user", "Vì sao service lỗi?"], ["agent", "Do bộ nhớ."]]);
    expect(conversation.messages[1]).toMatchObject({ costUsd: 0.01, partial: false });
    expect(conversation.turns).toBe(1);
  });

  it("history row counts questions from turns, not loaded messages (G7-04)", () => {
    // Danh sách từ server chưa tải tin nhắn (messages rỗng) nhưng có turns.
    expect(turnCountLabel({ turns: 3, messages: [] })).toBe("3 lượt hỏi");
    // Cuộc vừa hỏi xong ở máy: messages có trước khi danh sách tải lại.
    expect(turnCountLabel({ turns: 0, messages: [{ role: "user", text: "a", at: "" }, { role: "agent", text: "b", at: "" }] })).toBe("1 lượt hỏi");
    expect(turnCountLabel({ turns: 0, messages: [] })).toBeNull();
  });

  it("groups sessions by local update day", () => {
    const now = new Date(2026, 10, 26, 15).getTime();
    const dates = [26, 25, 21, 1].map((day, i) => ({
      id: String(i), title: "session", createdAt: "", updatedAt: new Date(2026, 10, day, 9).toISOString(), messages: [], turns: 0, incidentId: null,
    }));
    expect(groupByDate(dates, now).map((g) => g.label)).toEqual(["Hôm nay", "Hôm qua", "7 ngày qua", "Cũ hơn"]);
  });

  it("loads every backend page and sends the last session as the next cursor", async () => {
    const firstPage = Array.from({ length: 100 }, (_, i) => session(String(i).padStart(32, "0")));
    const secondPage = Array.from({ length: 100 }, (_, i) => session(String(i + 100).padStart(32, "0")));
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(firstPage), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(secondPage), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));
    vi.stubGlobal("fetch", fetch);

    const result = await loadConversations();

    expect(result).toHaveLength(200);
    expect(fetch).toHaveBeenCalledTimes(3);
    expect(String(fetch.mock.calls[1][0])).toContain(`cursor=${String(99).padStart(32, "0")}`);
    expect(fetch.mock.calls[0][1]).toMatchObject({ credentials: "include" });
  });

  it("loads a session detail and deletes it through the backend", async () => {
    const id = "a".repeat(32);
    const detail = { session: session(id), turns: [{ seq: 1, question: "Question?", answer: "Answer.", tool_calls: [], partial: false, cost_usd: 0, at: "2026-11-26T02:00:00Z" }] };
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(detail), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);

    expect((await loadConversation(id)).messages.map((m) => m.text)).toEqual(["Question?", "Answer."]);
    await deleteConversation(id);
    expect(fetch.mock.calls[1][1]).toMatchObject({ method: "DELETE", credentials: "include" });
  });

  it("preserves 404 from a missing or unauthorized session", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "not found" } }), { status: 404 })));
    await expect(loadConversation("a".repeat(32))).rejects.toMatchObject({ status: 404, code: "NOT_FOUND" });
  });
});
