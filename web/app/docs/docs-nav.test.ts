import { describe, expect, it } from "vitest";

import { chapterHref, neighbours, resolveChapterId } from "./docs-nav";

const IDS = ["01", "02", "03"];

describe("resolveChapterId", () => {
  it("nhận số có và không có số 0 đầu", () => {
    expect(resolveChapterId("02", IDS)).toBe("02");
    expect(resolveChapterId("3", IDS)).toBe("03");
  });
  it("thiếu hoặc sai thì về chương đầu", () => {
    expect(resolveChapterId(null, IDS)).toBe("01");
    expect(resolveChapterId("99", IDS)).toBe("01");
    expect(resolveChapterId("abc", IDS)).toBe("01");
  });
});

describe("neighbours", () => {
  it("chương giữa có cả trước và sau", () => {
    expect(neighbours("02", IDS)).toEqual({ prev: "01", next: "03" });
  });
  it("hai đầu trả null", () => {
    expect(neighbours("01", IDS).prev).toBeNull();
    expect(neighbours("03", IDS).next).toBeNull();
  });
});

it("chapterHref", () => {
  expect(chapterHref("05")).toBe("/docs?c=05");
});
