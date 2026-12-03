import { describe, expect, it } from "vitest";

import type { Incident } from "@/lib/types";
import {
  deriveNotifications,
  formatRelative,
  markAllRead,
  markRead,
  parseReadIds,
  serializeReadIds,
  unreadCount,
} from "./notifications";

const inc = (id: string, status: Incident["status"], last = "2026-11-20T02:00:00Z", resolved: string | null = null): Incident => ({
  id,
  status,
  severity: "error",
  services: ["frontend"],
  root_cause: null,
  confidence: null,
  alert_ids: [],
  opened_at: last,
  last_alert_at: last,
  resolved_at: resolved,
  commander: null,
  commander_since: null,
  timeline: [],
});

const items = deriveNotifications([
  inc("a", "awaiting_approval", "2026-11-20T02:30:00Z"),
  inc("b", "executing"),
  inc("c", "resolved", "2026-11-20T01:00:00Z", "2026-11-20T03:00:00Z"),
  inc("d", "failed", "2026-11-20T02:00:00Z"),
]);

describe("deriveNotifications", () => {
  it("chỉ lấy trạng thái đáng chú ý, mới nhất trước", () => {
    expect(items.map((i) => i.id)).toEqual(["c:resolved", "a:awaiting_approval", "d:failed"]);
  });
  it("đổi trạng thái thì id đổi (thông báo mới, chưa đọc)", () => {
    expect(deriveNotifications([inc("a", "failed")])[0].id).toBe("a:failed");
  });
});

describe("đọc / chưa đọc", () => {
  it("ban đầu tất cả chưa đọc", () => {
    expect(unreadCount(items, new Set())).toBe(3);
  });
  it("markRead chỉ đổi đúng một thông báo và không sửa tập gốc", () => {
    const base = new Set<string>();
    const next = markRead(base, "a:awaiting_approval");
    expect(base.size).toBe(0);
    expect(unreadCount(items, next)).toBe(2);
  });
  it("hết chưa đọc thì về 0 (chuông tắt chấm)", () => {
    let r = new Set<string>();
    for (const i of items) r = markRead(r, i.id);
    expect(unreadCount(items, r)).toBe(0);
  });
  it("markAllRead xóa mọi chưa đọc, danh sách giữ nguyên", () => {
    const r = markAllRead(new Set(), items);
    expect(unreadCount(items, r)).toBe(0);
    expect(items).toHaveLength(3);
  });
});

describe("lưu bền", () => {
  it("round-trip", () => {
    const r = markRead(new Set(), "x");
    expect([...parseReadIds(serializeReadIds(r))]).toEqual(["x"]);
  });
  it.each([null, "", "{oops", '{"a":1}'])("dữ liệu hỏng %j thì rỗng", (raw) => {
    expect(parseReadIds(raw).size).toBe(0);
  });
  it("lọc phần tử không phải chuỗi", () => {
    expect([...parseReadIds('["a",1,null]')]).toEqual(["a"]);
  });
  it("cắt bớt id cũ khi quá nhiều", () => {
    const big = new Set(Array.from({ length: 300 }, (_, i) => `id${i}`));
    const out = parseReadIds(serializeReadIds(big));
    expect(out.size).toBe(200);
    expect(out.has("id299")).toBe(true);
    expect(out.has("id0")).toBe(false);
  });
});

describe("formatRelative", () => {
  const now = Date.parse("2026-11-20T12:00:00Z");
  it.each([
    ["2026-11-20T11:59:40Z", "Vừa xong"],
    ["2026-11-20T11:45:00Z", "15 phút trước"],
    ["2026-11-20T10:00:00Z", "2 giờ trước"],
    ["2026-11-17T12:00:00Z", "3 ngày trước"],
  ])("%s -> %s", (iso, expected) => {
    expect(formatRelative(iso, now)).toBe(expected);
  });
});
