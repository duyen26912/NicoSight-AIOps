import { describe, expect, it } from "vitest";

import { conversationFromDetail, groupByDate } from "./chat-history";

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

  it("groups sessions by local update day", () => {
    const now = new Date(2026, 10, 26, 15).getTime();
    const dates = [26, 25, 21, 1].map((day, i) => ({
      id: String(i), title: "session", createdAt: "", updatedAt: new Date(2026, 10, day, 9).toISOString(), messages: [], turns: 0, incidentId: null,
    }));
    expect(groupByDate(dates, now).map((g) => g.label)).toEqual(["Hôm nay", "Hôm qua", "7 ngày qua", "Cũ hơn"]);
  });
});
