// Trang Phê duyệt (G5-41): gom mã đề xuất từ audit, chia tab, tác động, bộ lọc kết hợp.
import { describe, expect, it } from "vitest";

import type { AuditRecord, BlastRadius, Incident, Proposal } from "@/lib/types";

import { applyFilters, approvalRows, countByTab, EMPTY_FILTERS, impactOf, proposalRefs, tabOf } from "./data";

const record = (id: number, action: string, target: string | null) => ({ id, action, target }) as AuditRecord;

const blast = (disruption: BlastRadius["disruption"], services: string[] = []) => ({ disruption, services }) as BlastRadius;

const proposal = (id: string, over: Partial<Proposal> = {}) =>
  ({
    id,
    incident_id: "inc-1",
    target: "paymentservice",
    status: "pending",
    requester: "sre1",
    submitted_at: "2026-01-01T00:00:00Z",
    created_at: "2026-01-01T00:00:00Z",
    blast_radius: null,
    ...over,
  }) as Proposal;

const incident = { id: "inc-1", severity: "critical", services: ["checkoutservice"] } as unknown as Incident;

describe("proposalRefs", () => {
  it("chỉ lấy đề xuất đã gửi duyệt, kèm id bản ghi mới nhất của nó", () => {
    const refs = proposalRefs([
      record(5, "proposal.approve", "p_a"),
      record(4, "proposal.submit", "p_a"),
      record(3, "proposal.create", "p_draft"),
      record(2, "incident.view", "inc-1"),
      record(1, "auth.login", null),
    ]);
    expect([...refs]).toEqual([["p_a", 5]]);
  });
});

describe("tabOf", () => {
  it("duyệt rồi (kể cả chạy lỗi) vào Đã phê duyệt; nháp và hết hạn không thuộc tab nào", () => {
    const statuses = ["pending", "executing", "executed", "rolled_back", "escalated", "rejected"] as const;
    expect(statuses.map(tabOf)).toEqual(["pending", "approved", "approved", "approved", "approved", "rejected"]);
    expect(tabOf("draft")).toBeNull();
    expect(tabOf("expired")).toBeNull();
  });
});

describe("impactOf", () => {
  it("suy từ blast radius, thiếu dữ liệu thì Chưa rõ", () => {
    expect(impactOf(blast("none", ["frontend"]))).toBe("low");
    expect(impactOf(blast("brief"))).toBe("medium");
    expect(impactOf(blast("brief", ["frontend"]))).toBe("high");
    expect(impactOf(blast("unknown"))).toBe("unknown");
    expect(impactOf(null)).toBe("unknown");
  });
});

describe("approvalRows + applyFilters", () => {
  const rows = approvalRows(
    [
      proposal("p_old"),
      proposal("p_new", { submitted_at: "2026-01-02T00:00:00Z", requester: "sre2", blast_radius: blast("none") }),
      proposal("p_no", { status: "rejected", incident_id: "inc-gone", target: "cartservice", submitted_at: "2025-12-31T00:00:00Z" }),
      proposal("p_draft", { status: "draft" }),
    ],
    [incident],
  );

  it("mỗi đề xuất một dòng, gửi gần nhất lên đầu; thiếu incident thì không có mức độ", () => {
    expect(rows.map((r) => r.proposal.id)).toEqual(["p_new", "p_old", "p_no"]);
    expect(rows[2].severity).toBeNull();
    expect(countByTab(rows)).toEqual({ pending: 2, approved: 0, rejected: 1 });
  });

  it("tìm theo mã incident / service và kết hợp nhiều bộ lọc", () => {
    const ids = (f: Partial<typeof EMPTY_FILTERS>) => applyFilters(rows, { ...EMPTY_FILTERS, ...f }).map((r) => r.proposal.id);
    expect(ids({ q: "CHECKOUT" })).toEqual(["p_new", "p_old"]);
    expect(ids({ q: "inc-gone" })).toEqual(["p_no"]);
    expect(ids({ severity: "critical", sender: "sre2", impact: "low", service: "paymentservice" })).toEqual(["p_new"]);
    expect(ids({ severity: "critical", status: "rejected" })).toEqual([]);
  });
});
