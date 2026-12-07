import { describe, expect, it } from "vitest";

import type { Proposal, RCAResult } from "@/lib/types";

import { computedWhen, dryRunWhen, podGoneHint, recheckReason, replicaChange, staleDiagnosis, undoCommandNote } from "./proposal-facts";

const base = {
  id: "p_1",
  incident_id: "inc-1",
  namespace: "boutique",
  status: "pending",
  created_by: "agent",
  rationale: "",
  action: "scale",
  target: "cartservice",
  replicas: 2,
  previous_replicas: null,
  dry_run: null,
  rollback: "",
  blast_radius: null,
  requester: "sre1",
  approver: null,
  comment: null,
  reject_reason: null,
  recheck: null,
  execution_output: null,
  error: null,
  created_at: "2026-12-06T15:18:00Z",
  submitted_at: null,
  expires_at: null,
  decided_at: null,
  finished_at: null,
} as unknown as Proposal;
const NOW = Date.parse("2026-12-06T15:20:00Z");

describe("replicaChange", () => {
  it("dùng số đọc lúc tạo khi chưa chạy, số trước khi chạy khi đã chạy", () => {
    expect(replicaChange({ ...base, current_replicas: 1 })).toEqual({ from: 1, to: 2, measured: "created" });
    expect(replicaChange({ ...base, current_replicas: 1, previous_replicas: 3 })).toEqual({ from: 3, to: 2, measured: "executed" });
    expect(replicaChange(base)).toEqual({ from: null, to: 2, measured: null });
  });
});

describe("dryRunWhen / computedWhen", () => {
  it("nói rõ giai đoạn và thời điểm; đề xuất cũ không có thì null", () => {
    expect(dryRunWhen({ ok: true, output: "", at: "2026-12-06T15:18:00Z", phase: "create" }, NOW)).toMatch(/^lúc tạo đề xuất · /);
    expect(dryRunWhen({ ok: true, output: "", at: "2026-12-06T15:19:00Z", phase: "recheck" }, NOW)).toMatch(/^kiểm lại lúc duyệt · /);
    expect(dryRunWhen({ ok: true, output: "" }, NOW)).toBeNull();
    expect(computedWhen(null, NOW)).toBeNull();
    expect(computedWhen("2026-12-06T15:18:00Z", NOW)).toMatch(/^tính /);
  });
});

describe("recheckReason", () => {
  it("chỉ trả lý do khi recheck chặn", () => {
    expect(recheckReason({ ...base, recheck: { policy: "pass", dry_run: "pass", reason: null } })).toBeNull();
    expect(recheckReason({ ...base, recheck: { policy: "fail", dry_run: "not_run", reason: "ngoài allowlist" } })).toBe("ngoài allowlist");
    expect(recheckReason({ ...base, recheck: { policy: "pass", dry_run: "fail" } })).toBeNull(); // đề xuất cũ, không lưu lý do
  });
});

describe("staleDiagnosis", () => {
  const rca = { finished_at: "2026-12-06T15:30:00Z" } as RCAResult;
  it("báo khi đề xuất sinh từ lần chẩn đoán khác lần đang hiện", () => {
    expect(staleDiagnosis({ ...base, diagnosed_at: "2026-12-06T15:18:00Z" }, rca)).toEqual({
      proposalAt: "2026-12-06T15:18:00Z",
      rcaAt: "2026-12-06T15:30:00Z",
    });
    expect(staleDiagnosis({ ...base, diagnosed_at: "2026-12-06T15:30:00Z" }, rca)).toBeNull();
    expect(staleDiagnosis(base, rca)).toBeNull();
  });
});

describe("undoCommandNote", () => {
  it("chỉ với rollout_undo", () => {
    expect(undoCommandNote(base)).toBeNull();
    expect(undoCommandNote({ ...base, action: "rollout_undo", from_revision: 5, revision: 4 })).toContain("revision 5");
  });
});

describe("podGoneHint (G6-17)", () => {
  const gone = {
    ...base,
    action: "delete_pod",
    pod: "cart-0",
    status: "escalated",
    dry_run: { ok: false, output: "x", code: "pod_gone" },
  } as unknown as Proposal;
  it("chỉ khi xoá pod bị dừng vì pod không còn / bị thay", () => {
    expect(podGoneHint(gone)?.title).toContain("cart-0");
    expect(podGoneHint({ ...gone, dry_run: { ok: false, output: "x", code: "pod_replaced" } })?.title).toContain("thay");
    expect(podGoneHint({ ...gone, status: "executed" })).toBeNull();
    expect(podGoneHint({ ...gone, dry_run: { ok: false, output: "403" } })).toBeNull();
  });
});
