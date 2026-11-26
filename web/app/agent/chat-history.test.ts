// Lịch sử chat lưu trên trình duyệt: đọc an toàn, giới hạn, tiêu đề, nhóm theo ngày.
import { describe, expect, it } from "vitest";

import {
  groupByDate,
  MAX_CONVERSATIONS,
  MAX_MESSAGES,
  parseConversations,
  removeConversation,
  storageKey,
  titleFrom,
  toConversation,
  upsertConversation,
  type StoredMessage,
} from "./chat-history";

const msg = (role: StoredMessage["role"], text: string, at: string): StoredMessage => ({ role, text, at });

describe("chat history", () => {
  it("separates storage per account", () => {
    expect(storageKey("sre1")).not.toBe(storageKey("lead1"));
    expect(storageKey(null)).toBe("nicosight.agent-chats.v1.anon");
  });

  it("title = first user question, shortened", () => {
    expect(titleFrom([msg("agent", "hi", "2026-11-26T01:00:00Z"), msg("user", "  Vì sao   cart chậm? ", "2026-11-26T01:00:01Z")])).toBe(
      "Vì sao cart chậm?",
    );
    expect(titleFrom([msg("user", "x".repeat(100), "2026-11-26T01:00:00Z")])).toHaveLength(60);
    expect(titleFrom([])).toBe("Cuộc trò chuyện mới");
  });

  it("parse ignores garbage and broken records, newest first", () => {
    expect(parseConversations("not json")).toEqual([]);
    expect(parseConversations('{"a":1}')).toEqual([]);
    const a = toConversation("a", [msg("user", "A", "2026-11-26T01:00:00Z")]);
    const b = toConversation("b", [msg("user", "B", "2026-11-26T02:00:00Z")]);
    const raw = JSON.stringify([a, { id: 1 }, { ...b, messages: [{ role: "hacker", text: 1 }] }, b]);
    expect(parseConversations(raw).map((c) => c.id)).toEqual(["b", "a"]);
  });

  it("upsert replaces by id and caps conversations / messages", () => {
    let list = Array.from({ length: MAX_CONVERSATIONS + 5 }, (_, i) =>
      toConversation(`c${i}`, [msg("user", `q${i}`, new Date(Date.UTC(2026, 10, 1, 0, i)).toISOString())]),
    ).reduce(upsertConversation, [] as ReturnType<typeof toConversation>[]);
    expect(list).toHaveLength(MAX_CONVERSATIONS);
    expect(list[0].id).toBe(`c${MAX_CONVERSATIONS + 4}`);
    const many = Array.from({ length: MAX_MESSAGES + 10 }, (_, i) => msg("user", `m${i}`, "2026-11-26T03:00:00Z"));
    list = upsertConversation(list, toConversation("c0", many));
    expect(list.filter((c) => c.id === "c0")).toHaveLength(1);
    expect(list[0].messages).toHaveLength(MAX_MESSAGES);
    expect(removeConversation(list, "c0").some((c) => c.id === "c0")).toBe(false);
  });

  it("groups by local day", () => {
    const now = new Date(2026, 10, 26, 15, 0).getTime();
    const at = (d: number, h = 9) => new Date(2026, 10, d, h).toISOString();
    const list = [
      toConversation("t", [msg("user", "t", at(26))]),
      toConversation("y", [msg("user", "y", at(25))]),
      toConversation("w", [msg("user", "w", at(21))]),
      toConversation("o", [msg("user", "o", at(1))]),
    ];
    expect(groupByDate(list, now).map((g) => [g.label, g.items.map((c) => c.id)])).toEqual([
      ["Hôm nay", ["t"]],
      ["Hôm qua", ["y"]],
      ["7 ngày qua", ["w"]],
      ["Cũ hơn", ["o"]],
    ]);
  });
});
