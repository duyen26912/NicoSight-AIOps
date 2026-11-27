// G4-15: bộ lọc lý do bị từ chối, markdown runbook, và mock thu hồi (SRE bị chặn như backend).
import { describe, expect, it } from "vitest";

import { parseBlocks, runbookIdFromHref } from "@/components/markdown-lite";
import { mocks } from "@/lib/mocks";
import type { RejectionMemoryItem } from "@/lib/types";

import {
  applyRejectionFilters,
  datasetLabel,
  distinctActions,
  distinctServices,
  EMPTY_FILTERS,
  hasActiveFilters,
  trainMatrix,
} from "./display";
import { rejectionActionText } from "./retract-dialog";

const items = mocks.knowledge.rejections.items as RejectionMemoryItem[];

describe("rejection filters", () => {
  it("no filter keeps everything", () => {
    expect(applyRejectionFilters(items, EMPTY_FILTERS)).toHaveLength(items.length);
    expect(hasActiveFilters(EMPTY_FILTERS)).toBe(false);
  });

  it("filters by status", () => {
    const retracted = applyRejectionFilters(items, { ...EMPTY_FILTERS, status: "retracted" });
    expect(retracted.length).toBeGreaterThan(0);
    expect(retracted.every((r) => r.status === "retracted")).toBe(true);
  });

  it("service matches concluded service or target, like the backend", () => {
    const r = { ...items[0], service: "cartservice", target: "frontend" };
    expect(applyRejectionFilters([r], { ...EMPTY_FILTERS, service: "frontend" })).toHaveLength(1);
    expect(applyRejectionFilters([r], { ...EMPTY_FILTERS, service: "cartservice" })).toHaveLength(1);
    expect(applyRejectionFilters([r], { ...EMPTY_FILTERS, service: "adservice" })).toHaveLength(0);
  });

  it("search looks at reason and incident id, case-insensitive", () => {
    const first = items[0];
    expect(applyRejectionFilters(items, { ...EMPTY_FILTERS, q: first.incident_id!.toUpperCase() })).toContainEqual(first);
    expect(applyRejectionFilters(items, { ...EMPTY_FILTERS, q: "không-có-chuỗi-này" })).toHaveLength(0);
  });

  it("distinct options are sorted and unique", () => {
    const services = distinctServices(items);
    expect(services).toEqual([...new Set(services)].sort());
    expect(distinctActions(items)).toContain("rollout_restart");
  });
});

describe("rejectionActionText", () => {
  it("formats allowlisted actions as kubectl-like text", () => {
    expect(rejectionActionText({ action: "scale", target: "frontend", replicas: 3 })).toBe("scale deployment/frontend --replicas=3");
  });

  it("falls back for unknown actions", () => {
    expect(rejectionActionText({ action: "increase_limit", target: "paymentservice", replicas: null })).toBe("increase_limit paymentservice");
    expect(rejectionActionText({ action: null, target: null, replicas: null })).toBe("—");
  });
});

describe("markdown-lite", () => {
  it("parses list, table and paragraph", () => {
    const blocks = parseBlocks("Mở đầu\n\n- a\n- b\n\n| A | B |\n|---|---|\n| 1 | 2 |");
    expect(blocks.map((b) => b.kind)).toEqual(["para", "list", "table"]);
    expect(blocks[2]).toMatchObject({ header: ["A", "B"], rows: [["1", "2"]] });
  });

  it("maps runbook links to runbook ids (with section)", () => {
    expect(runbookIdFromHref("rb-06-pod-failure.md")).toBe("rb-06-pod-failure");
    expect(runbookIdFromHref("../runbooks/rb-01-cpu-saturation.md#phan-biet")).toBe("rb-01-cpu-saturation#phan-biet");
    expect(runbookIdFromHref("https://example.com")).toBeNull();
  });
});

describe("train breakdown (G4-14 train_breakdown)", () => {
  const summary = mocks.knowledge.summary;

  it("matrix totals match the train_incident source count", () => {
    const m = trainMatrix(summary.train_breakdown);
    const train = summary.sources.find((s) => s.source === "train_incident")!;
    expect(m.total).toBe(train.count);
    expect(m.datasets).toEqual(["re1-ob", "re2-ss"]);
    expect(m.faults).toContain("socket");
    expect(m.count["re1-ob"].socket).toBe(0); // RE1-OB không có socket: ô trống, không bị thiếu cột
    expect(Object.values(m.rowTotal).reduce((a, b) => a + b, 0)).toBe(m.total);
    expect(Object.values(m.colTotal).reduce((a, b) => a + b, 0)).toBe(m.total);
  });

  it("empty breakdown gives an empty matrix", () => {
    expect(trainMatrix([])).toMatchObject({ datasets: [], faults: [], total: 0, withVector: 0 });
  });

  it("dataset labels name the system", () => {
    expect(datasetLabel("re1-ob")).toBe("RE1-OB (Online Boutique)");
    expect(datasetLabel("re2-ss")).toBe("RE2-SS (Sock Shop)");
    expect(datasetLabel("unknown")).toBe("Không rõ bộ");
  });
});
