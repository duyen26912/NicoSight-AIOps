import { describe, expect, it } from "vitest";

import { chapterAt, CHAPTERS, choose, controlsAt, cursorAt, DIAGNOSE_AT, DURATION, frameAt, NO_CHOICE, RCA_TEXT, TRIAGE_AT } from "./video";

describe("dòng thời gian video Xem NicoSight", () => {
  it("chọn đúng chương theo thời điểm", () => {
    expect([0, 2.19, 2.2, 4.6, 9.4, 12.4, DURATION].map(chapterAt)).toEqual([0, 0, 1, 2, 3, 4, 4]);
  });

  it("phân loại xong ba bước rồi mới tới đề xuất", () => {
    expect(frameAt(2.3)).toMatchObject({ agent: true, steps: 0, proposed: false });
    expect(frameAt(4)).toMatchObject({ steps: 3, proposed: true });
  });

  it("gõ xong root cause rồi mới hiện đề xuất, duyệt sau khi xem bằng chứng", () => {
    expect(frameAt(4.7).typed).toBe("");
    expect(frameAt(6.7)).toMatchObject({ typed: RCA_TEXT, typing: false, grounding: 1, remediation: false });
    expect(frameAt(8.2)).toMatchObject({ evidence: true, approved: false });
    expect(frameAt(9.1)).toMatchObject({ evidence: false, approved: true, runs: 0 });
  });

  it("Executor chạy đủ bước rồi mới báo đã xử lý và chuyển sang tổng kết", () => {
    expect(frameAt(10)).toMatchObject({ runs: 1, resolved: false });
    expect(frameAt(11.6)).toMatchObject({ runs: 3, resolved: true, summary: false });
    expect(frameAt(12.5).summary).toBe(true);
  });

  it("con trỏ chỉ xuất hiện trong đoạn duyệt", () => {
    expect(cursorAt(1)).toBeNull();
    expect(cursorAt(8)).toMatchObject({ enter: 1, blend: 0 });
    expect(cursorAt(9.2)?.blend).toBe(1);
    expect(cursorAt(9.5)).toBeNull();
  });

  // G7-03 peer review (inc_0042): duyệt ở bước 3, về bước 2 rồi quay lại bước 3 thì nút trở về "Duyệt".
  it("giữ lựa chọn của người xem khi chuyển qua lại giữa các bước", () => {
    const diagnose = CHAPTERS.find((c) => c.at === DIAGNOSE_AT)!.at;
    const triage = CHAPTERS.find((c) => c.at === TRIAGE_AT)!.at;
    expect(controlsAt(6, NO_CHOICE).approved).toBe(false);

    const approved = choose(NO_CHOICE, controlsAt(6, NO_CHOICE), "approved");
    expect(controlsAt(triage, approved).approved).toBe(true);
    expect(controlsAt(diagnose, approved)).toEqual({ approved: true, evidence: false });

    const both = choose(approved, controlsAt(diagnose, approved), "evidence");
    expect(controlsAt(diagnose, both)).toEqual({ approved: true, evidence: true });
    // Video tới đoạn tự tắt bằng chứng cũng không ghi đè lựa chọn.
    expect(controlsAt(DIAGNOSE_AT + 4.2, both).evidence).toBe(true);
  });

  it("chưa bấm gì thì nút đi theo video; Phát lại (NO_CHOICE) đưa về ban đầu", () => {
    expect(controlsAt(8.2, NO_CHOICE)).toEqual({ evidence: true, approved: false });
    expect(controlsAt(9.1, NO_CHOICE)).toEqual({ evidence: false, approved: true });
    expect(controlsAt(DIAGNOSE_AT, NO_CHOICE)).toEqual({ evidence: false, approved: false });
  });
});
