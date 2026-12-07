// Bộ lọc màn danh sách incident: G6-10 thêm `?review=` (review post-mortem), trục riêng với `status`.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentListItem } from "@/lib/types";

import { applyFilters, hasActiveFilters, REVIEW_ORDER, STATUS_ORDER, type Filters } from "./filters";

const NONE: Filters = { q: "", severity: null, service: null, range: null, status: null, ic: null, review: null };
const list = mocks.incidents as IncidentListItem[];
const ids = (f: Partial<Filters>) => applyFilters(list, { ...NONE, ...f }).map((i) => i.id);

describe("lọc theo review post-mortem", () => {
  it("chỉ 5 trạng thái của incident đã kết thúc; bộ lọc trạng thái incident giữ nguyên", () => {
    expect(REVIEW_ORDER).toEqual(["pending", "not_required", "in_review", "changes_requested", "closed"]);
    expect(STATUS_ORDER).toHaveLength(9);
  });

  it("khớp đúng review_status backend trả, kết hợp được với bộ lọc khác", () => {
    expect(ids({ review: "in_review" })).toEqual(["inc-9a0b1c2d3e"]);
    expect(ids({ review: "changes_requested" })).toEqual(["inc-0a1b2c3d4e"]);
    expect(ids({ review: "closed" })).toEqual([]);
    expect(ids({ review: "in_review", status: "expired" })).toEqual([]);
    expect(ids({})).toHaveLength(list.length);
  });

  it("incident thiếu review_status không khớp bộ lọc review nào", () => {
    const old = list.map((i) => ({ ...i, review_status: undefined }));
    expect(applyFilters(old, { ...NONE, review: "pending" })).toEqual([]);
  });

  it("đang lọc review thì có nút Xoá bộ lọc", () => {
    expect(hasActiveFilters(NONE)).toBe(false);
    expect(hasActiveFilters({ ...NONE, review: "closed" })).toBe(true);
  });
});

describe("applyFilters: IC (v2.41)", () => {
  it("'Chưa có người nhận' chỉ gồm incident còn mở; incident đã xử lý xong không cần IC", () => {
    const none = applyFilters(list, { ...NONE, ic: "none" });
    expect(none.length).toBeGreaterThan(0);
    expect(none.every((i) => !i.commander && i.status !== "resolved")).toBe(true);
    expect(list.some((i) => !i.commander && i.status === "resolved")).toBe(true);
  });
});
