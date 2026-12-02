import { describe, expect, it } from "vitest";

import mock from "@/lib/mocks/incident.awaiting_approval.json";
import type { Citation } from "@/lib/types";

import { citationHeading, groupCitations } from "./citations";

const fromMock = mock.rca.citations as Citation[];
// Mock backend sinh (scripts/gen_api_mocks.py) chưa có citation nguồn "rejection": thêm ở đây để thử đủ 3 nhóm.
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
  it("nhóm theo loại nguồn, đúng thứ tự runbook, Train, reject", () => {
    const groups = groupCitations([...citations].reverse());
    expect(groups.map((g) => g.source)).toEqual(["runbook", "train_incident", "rejection"]);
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
