import { describe, expect, it } from "vitest";

import { NAV } from "@/components/app-nav";

import {
  availableSteps,
  hasSeenTour,
  isLastStep,
  markTourSeen,
  nextIndex,
  prevIndex,
  primaryLabel,
  resetTour,
  TOUR_LENGTH,
  TOUR_STEPS,
  tourKey,
  type TourStorage,
} from "./tour";

function fakeStorage(): TourStorage & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  };
}

describe("các bước tour", () => {
  it("mỗi bước ứng với một mục sidebar có thật, không trùng", () => {
    const hrefs = NAV.map((n) => n.href);
    const used = TOUR_STEPS.map((s) => s.href);
    for (const href of used) expect(hrefs).toContain(href);
    expect(new Set(used).size).toBe(used.length);
  });

  it("mỗi bước có tiêu đề, mô tả ngắn và không dùng ký tự giữa dòng", () => {
    for (const s of TOUR_STEPS) {
      expect(s.title.length).toBeGreaterThan(0);
      expect(s.description.length).toBeLessThanOrEqual(320);
      expect(`${s.title}${s.description}${s.kicker}${s.note}`).not.toContain("·");
    }
  });

  it("bỏ bước có mục sidebar không tồn tại", () => {
    const steps = availableSteps(new Set(["/dashboard", "/agent"]));
    expect(steps.map((s) => s.href)).toEqual(["/dashboard", "/agent"]);
  });
});

describe("chuyển bước", () => {
  it("tiến và lùi trong giới hạn", () => {
    expect(nextIndex(0)).toBe(1);
    expect(nextIndex(TOUR_LENGTH - 1)).toBe(TOUR_LENGTH - 1);
    expect(prevIndex(0)).toBe(0);
    expect(prevIndex(3)).toBe(2);
  });

  it("nút chính đổi thành Bắt đầu ngay ở bước cuối", () => {
    expect(primaryLabel(0)).toBe("Tiếp tục");
    expect(isLastStep(TOUR_LENGTH - 1)).toBe(true);
    expect(primaryLabel(TOUR_LENGTH - 1)).toBe("Bắt đầu ngay");
  });
});

describe("trạng thái đã xem", () => {
  it("user mới chưa xem, đánh dấu rồi thì đã xem", () => {
    const s = fakeStorage();
    expect(hasSeenTour(s, "sre1")).toBe(false);
    markTourSeen(s, "sre1");
    expect(hasSeenTour(s, "sre1")).toBe(true);
  });

  it("lưu riêng theo user", () => {
    const s = fakeStorage();
    markTourSeen(s, "sre1");
    expect(hasSeenTour(s, "lead1")).toBe(false);
    expect(tourKey("sre1")).not.toBe(tourKey("lead1"));
  });

  it("reset để xem lại", () => {
    const s = fakeStorage();
    markTourSeen(s, "sre1");
    resetTour(s, "sre1");
    expect(hasSeenTour(s, "sre1")).toBe(false);
  });

  it("giá trị của bản cũ không tính là đã xem", () => {
    const s = fakeStorage();
    s.setItem(tourKey("sre1"), "0");
    expect(hasSeenTour(s, "sre1")).toBe(false);
  });

  it("không có storage hoặc storage lỗi thì không hiện tour và không ném lỗi", () => {
    expect(hasSeenTour(null, "sre1")).toBe(true);
    const broken: TourStorage = {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("denied");
      },
      removeItem: () => {
        throw new Error("denied");
      },
    };
    expect(hasSeenTour(broken, "sre1")).toBe(true);
    expect(() => markTourSeen(broken, "sre1")).not.toThrow();
    expect(() => resetTour(broken, "sre1")).not.toThrow();
  });
});
