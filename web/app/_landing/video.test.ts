import { describe, expect, it } from "vitest";

import { chapterAt, cursorAt, frameAt, RCA_TEXT } from "./video";

describe("dòng thời gian video Xem Nico AI", () => {
  it("chọn đúng chương theo thời điểm", () => {
    expect([0, 1.79, 1.8, 4.8, 6.8, 12.5].map(chapterAt)).toEqual([0, 0, 1, 2, 3, 3]);
  });

  it("gõ xong root cause rồi mới hiện đề xuất, duyệt sau khi xem bằng chứng", () => {
    expect(frameAt(1).typed).toBe("");
    expect(frameAt(3.5)).toMatchObject({ typed: RCA_TEXT, typing: false, grounding: 1, remediation: false });
    expect(frameAt(5)).toMatchObject({ evidence: true, approved: false });
    expect(frameAt(6)).toMatchObject({ evidence: false, approved: true, summary: false });
    expect(frameAt(7).summary).toBe(true);
  });

  it("con trỏ chỉ xuất hiện trong đoạn duyệt", () => {
    expect(cursorAt(1)).toBeNull();
    expect(cursorAt(5)).toMatchObject({ enter: 1, blend: 0 });
    expect(cursorAt(6)?.blend).toBe(1);
  });
});
