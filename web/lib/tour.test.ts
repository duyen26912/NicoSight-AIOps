import { describe, expect, it } from "vitest";

import { NAV } from "@/components/app-nav";

import {
  ALL_TOUR_IDS,
  availableSteps,
  computeCardPosition,
  hasSeenTour,
  isLastStep,
  markTourSeen,
  nextIndex,
  incidentTourForView,
  pageToursForPath,
  prevIndex,
  primaryLabel,
  resetAllTours,
  resetTour,
  TOUR_LENGTH,
  TOUR_STEPS,
  TOUR_VERSION,
  tourFitsPage,
  TOURS,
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

describe("các bước tour chính", () => {
  it("mỗi bước ứng với một mục điều hướng có thật, phủ đủ mọi mục trong NAV, không trùng", () => {
    const hrefs = NAV.map((n) => n.href);
    const used = TOUR_STEPS.map((s) => s.href);
    for (const href of used) expect(hrefs).toContain(href);
    for (const href of hrefs) expect(used).toContain(href);
    expect(new Set(used).size).toBe(used.length);
  });

  it("mọi tour đều có lời chào, tiêu đề, mô tả ngắn, không dùng ký tự giữa dòng và không trùng target", () => {
    for (const id of ALL_TOUR_IDS) {
      const cfg = TOURS[id];
      expect(cfg.steps.length).toBeGreaterThan(0);
      expect(cfg.welcome.title.length).toBeGreaterThan(0);
      expect(cfg.welcome.description.length).toBeGreaterThan(0);
      expect(cfg.features).toHaveLength(3);
      const targets = cfg.steps.map((s) => s.target);
      expect(new Set(targets).size).toBe(targets.length);
      for (const s of cfg.steps) {
        expect(s.target).toBeTruthy();
        expect(s.title.length).toBeGreaterThan(0);
        expect(s.description.length).toBeLessThanOrEqual(320);
        expect(`${s.title}${s.description}`).not.toContain("·");
      }
    }
  });

  it("bỏ bước có mục sidebar không tồn tại", () => {
    const steps = availableSteps(new Set(["/dashboard", "/agent"]));
    expect(steps.map((s) => s.href)).toEqual(["/dashboard", "/agent"]);
  });
});

describe("nhận diện tour theo đường dẫn", () => {
  it("trang có tour riêng (trừ Tổng quan, Trợ lý AI, Cài đặt); trang chi tiết incident có hai tour", () => {
    expect(pageToursForPath("/incidents/inc-123")).toEqual(["incident-detail", "incident-tech"]);
    expect(pageToursForPath("/incidents")).toEqual(["incidents"]);
    expect(pageToursForPath("/incidents/inc-123/extra")).toEqual([]);
    expect(pageToursForPath("/approvals")).toEqual(["approvals"]);
    expect(pageToursForPath("/agent")).toEqual([]);
    expect(pageToursForPath("/memory")).toEqual(["memory"]);
    expect(pageToursForPath("/audit")).toEqual(["audit"]);
    expect(pageToursForPath("/finops")).toEqual(["finops"]);
    expect(pageToursForPath("/chaos")).toEqual(["chaos"]);
    expect(pageToursForPath("/eval")).toEqual(["eval"]);
    expect(pageToursForPath("/settings")).toEqual([]);
    expect(pageToursForPath("/dashboard")).toEqual([]);
    expect(pageToursForPath("/login")).toEqual([]);
  });

  it("mỗi mục sidebar trừ Tổng quan, Trợ lý AI, Cài đặt đều có tour trang", () => {
    const without = new Set(["/dashboard", "/agent", "/settings"]);
    for (const item of NAV) {
      if (without.has(item.href)) continue;
      expect(pageToursForPath(item.href).length).toBeGreaterThan(0);
    }
  });

  it("trang incident chọn tour theo chế độ xem đang mở", () => {
    expect(incidentTourForView("tech")).toBe("incident-tech");
    expect(incidentTourForView("nico")).toBe("incident-detail");
  });

  it("tour trang chỉ hiện khi trùng trang và trùng chế độ xem trang đang báo", () => {
    expect(tourFitsPage("main", "/dashboard", null)).toBe(true);
    expect(tourFitsPage("incident-tech", "/incidents/inc-1", "incident-tech")).toBe(true);
    expect(tourFitsPage("incident-detail", "/incidents/inc-1", "incident-tech")).toBe(false);
    expect(tourFitsPage("incident-tech", "/incidents/inc-1", "incident-detail")).toBe(false);
    expect(tourFitsPage("incident-tech", "/incidents/inc-1", null)).toBe(true);
    expect(tourFitsPage("incident-tech", "/finops", "finops")).toBe(false);
    expect(tourFitsPage("chaos", "/chaos", "chaos")).toBe(true);
  });
});

describe("tour Chi tiết kỹ thuật", () => {
  it("có một bước cho mỗi tab con, đúng thứ tự trên thanh tab", () => {
    const tabs = TOURS["incident-tech"].steps.map((s) => s.target).filter((t) => t?.startsWith("incident-tab-"));
    expect(tabs).toEqual(
      ["overview", "proposals", "suspects", "analysis", "trace", "alerts", "evidence", "sources", "timeline", "postmortem"].map(
        (t) => `incident-tab-${t}`,
      ),
    );
  });
});

describe("định vị card cạnh vùng sáng", () => {
  const card = { width: 384, height: 340 };
  const viewport = { width: 1280, height: 800 };

  it("đặt bên phải mục sidebar khi đủ chỗ", () => {
    const pos = computeCardPosition({ left: 12, top: 180, width: 220, height: 36 }, card, viewport, "right");
    expect(pos.left).toBe(248);
    expect(pos.top).toBeGreaterThanOrEqual(12);
    expect(pos.top + card.height).toBeLessThanOrEqual(viewport.height - 12);
  });

  it("đặt bên dưới mục ở đầu trang khi ưu tiên bottom và đủ chỗ", () => {
    const pos = computeCardPosition({ left: 300, top: 80, width: 680, height: 120 }, card, viewport, "bottom");
    expect(pos.top).toBe(216);
    expect(pos.left).toBeGreaterThanOrEqual(12);
  });

  it("đặt bên trái khi mục nằm sát mép phải", () => {
    const pos = computeCardPosition({ left: 720, top: 220, width: 520, height: 320 }, card, viewport, "left");
    expect(pos.left).toBe(720 - 16 - card.width);
  });

  it("đặt bên trên khi mục nằm sát đáy màn hình", () => {
    const pos = computeCardPosition({ left: 400, top: 700, width: 640, height: 64 }, card, viewport, "top");
    expect(pos.top).toBe(700 - 16 - card.height);
  });

  it("không tràn khỏi viewport khi vùng sáng chiếm gần hết màn hình", () => {
    const pos = computeCardPosition({ left: 20, top: 20, width: 1240, height: 760 }, card, viewport, "auto");
    expect(pos.left).toBeGreaterThanOrEqual(12);
    expect(pos.top).toBeGreaterThanOrEqual(12);
    expect(pos.left + card.width).toBeLessThanOrEqual(viewport.width - 12);
    expect(pos.top + card.height).toBeLessThanOrEqual(viewport.height - 12);
  });
});

describe("chuyển bước", () => {
  it("tiến và lùi trong giới hạn", () => {
    expect(nextIndex(0)).toBe(1);
    expect(nextIndex(TOUR_LENGTH - 1)).toBe(TOUR_LENGTH - 1);
    expect(prevIndex(0)).toBe(0);
    expect(prevIndex(3)).toBe(2);
  });

  it("nút chính đổi nhãn ở bước cuối", () => {
    expect(primaryLabel(0)).toBe("Tiếp tục");
    expect(isLastStep(TOUR_LENGTH - 1)).toBe(true);
    expect(primaryLabel(TOUR_LENGTH - 1)).toBe("Bắt đầu ngay");
    expect(primaryLabel(2, 3, "Đã hiểu")).toBe("Đã hiểu");
  });
});

describe("trạng thái đã xem", () => {
  it("user mới chưa xem, đánh dấu rồi thì đã xem", () => {
    const s = fakeStorage();
    expect(hasSeenTour(s, "sre1")).toBe(false);
    markTourSeen(s, "sre1");
    expect(hasSeenTour(s, "sre1")).toBe(true);
  });

  it("lưu riêng theo user và theo từng trang", () => {
    const s = fakeStorage();
    markTourSeen(s, "sre1", "main");
    expect(hasSeenTour(s, "lead1", "main")).toBe(false);
    expect(hasSeenTour(s, "sre1", "incident-detail")).toBe(false);
    expect(hasSeenTour(s, "sre1", "incident-tech")).toBe(false);
    expect(tourKey("sre1", "incident-tech")).not.toBe(tourKey("sre1", "incident-detail"));
    expect(hasSeenTour(s, "sre1", "finops")).toBe(false);
    expect(hasSeenTour(s, "sre1", "chaos")).toBe(false);
    expect(tourKey("sre1", "main")).not.toBe(tourKey("lead1", "main"));
    expect(tourKey("sre1", "finops")).not.toBe(tourKey("sre1", "main"));

    markTourSeen(s, "sre1", "finops");
    expect(hasSeenTour(s, "sre1", "finops")).toBe(true);
    expect(hasSeenTour(s, "sre1", "chaos")).toBe(false);
  });

  it("reset từng tour hoặc reset toàn bộ để xem lại", () => {
    const s = fakeStorage();
    for (const id of ALL_TOUR_IDS) markTourSeen(s, "sre1", id);
    resetTour(s, "sre1", "chaos");
    expect(hasSeenTour(s, "sre1", "chaos")).toBe(false);
    expect(hasSeenTour(s, "sre1", "finops")).toBe(true);

    resetAllTours(s, "sre1");
    for (const id of ALL_TOUR_IDS) expect(hasSeenTour(s, "sre1", id)).toBe(false);
  });

  it("giá trị của bản cũ không tính là đã xem", () => {
    const s = fakeStorage();
    s.setItem(tourKey("sre1"), String(TOUR_VERSION - 1));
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
    expect(() => resetAllTours(broken, "sre1")).not.toThrow();
  });
});
