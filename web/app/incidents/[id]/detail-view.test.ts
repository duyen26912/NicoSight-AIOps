import { describe, expect, it } from "vitest";

import { detailQuery, parseDetailLocation } from "./detail-view";

const q = (s: string) => new URLSearchParams(s);

describe("parseDetailLocation", () => {
  it("mặc định là NicoSight", () => {
    expect(parseDetailLocation(q(""))).toEqual({ view: "nico", tab: "overview" });
  });

  it("chế độ kỹ thuật + tab", () => {
    expect(parseDetailLocation(q("view=tech&tab=evidence"))).toEqual({ view: "tech", tab: "evidence" });
    expect(parseDetailLocation(q("view=tech"))).toEqual({ view: "tech", tab: "overview" });
    expect(parseDetailLocation(q("view=tech&tab=lạ"))).toEqual({ view: "tech", tab: "overview" });
  });

  it("view lạ → NicoSight", () => {
    expect(parseDetailLocation(q("view=abc&tab=evidence"))).toEqual({ view: "nico", tab: "overview" });
  });

  it("link cũ: #proposal-{id} → tab Đề xuất, #quyet-dinh → NicoSight", () => {
    expect(parseDetailLocation(q(""), "#proposal-p_1")).toEqual({ view: "tech", tab: "proposals" });
    expect(parseDetailLocation(q(""), "#quyet-dinh")).toEqual({ view: "nico", tab: "overview" });
  });
});

describe("detailQuery", () => {
  it("NicoSight bỏ view / tab, giữ tham số khác", () => {
    expect(detailQuery(q("view=tech&tab=alerts&x=1"), { view: "nico", tab: "alerts" })).toBe("?x=1");
    expect(detailQuery(q(""), { view: "nico", tab: "overview" })).toBe("");
  });

  it("kỹ thuật: Tổng quan không ghi tab", () => {
    expect(detailQuery(q(""), { view: "tech", tab: "overview" })).toBe("?view=tech");
    expect(detailQuery(q("view=tech"), { view: "tech", tab: "postmortem" })).toBe("?view=tech&tab=postmortem");
  });

  it("đọc lại đúng cái đã ghi", () => {
    const loc = { view: "tech", tab: "sources" } as const;
    expect(parseDetailLocation(q(detailQuery(q(""), loc).slice(1)))).toEqual(loc);
  });
});
