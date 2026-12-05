import { describe, expect, it } from "vitest";

import mock from "@/lib/mocks/incident.awaiting_approval.json";
import type { Citation } from "@/lib/types";

import { citationHeading, groupCitations, postMortemCitationHref } from "./citations";

const fromMock = mock.rca.citations as Citation[];
// Thêm citation nguồn "rejection" để thử đủ bốn nhóm.
const rejection: Citation = {
  source: "rejection",
  ref: "rej-p_5e6f7a8b",
  title: "Từ chối rollout_restart paymentservice (inc-4d5e6f7a8b)",
  excerpt: "Lý do từ chối: Restart không giúp",
  location: "proposal:p_5e6f7a8b",
  score: null,
};
const citations = [...fromMock, rejection];

describe("groupCitations", () => {
  it("nhóm theo thứ tự runbook, Train, đề xuất bị từ chối và post-mortem", () => {
    const groups = groupCitations([...citations].reverse());
    expect(groups.map((g) => g.source)).toEqual(["runbook", "train_incident", "rejection", "postmortem"]);
    expect(groups.flatMap((g) => g.items)).toHaveLength(citations.length);
  });

  it("bỏ nhóm rỗng", () => {
    expect(groupCitations(citations.filter((c) => c.source === "train_incident")).map((g) => g.source)).toEqual([
      "train_incident",
    ]);
  });

  it("RCA cũ không có citations → rỗng", () => {
    expect(groupCitations(undefined)).toEqual([]);
    expect(groupCitations([])).toEqual([]);
  });

  it("mock giữ references bằng đúng citations[].ref", () => {
    expect(mock.rca.references).toEqual(fromMock.map((c) => c.ref));
  });
});

describe("postMortemCitationHref", () => {
  it("mở tab kỹ thuật Post-mortem với hoặc không có hậu tố chỉ mục", () => {
    const href = "/incidents/inc-9a0b1c2d3e?view=tech&tab=postmortem";
    expect(postMortemCitationHref("pm-inc-9a0b1c2d3e")).toBe(href);
    expect(postMortemCitationHref("pm-inc-9a0b1c2d3e#nguyen-nhan")).toBe(href);
  });

  it("bỏ qua citation sai dạng hoặc có thành phần đường dẫn", () => {
    expect(postMortemCitationHref("rb-02-memory-oom#phan-biet")).toBeNull();
    expect(postMortemCitationHref("pm-inc-xyz/../../")).toBeNull();
  });
});

describe("citationHeading", () => {
  it("tách tên runbook và tên mục", () => {
    expect(citationHeading({ title: "Memory leak · Phân biệt", ref: "rb-02#x" })).toEqual({
      title: "Memory leak",
      section: "Phân biệt",
    });
  });

  it("không có tiêu đề → dùng ref", () => {
    expect(citationHeading({ title: "", ref: "re1-ob-0002" })).toEqual({ title: "re1-ob-0002", section: null });
  });
});
