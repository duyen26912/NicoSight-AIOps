// §5.3: khoá namespace/target so khớp chính xác; 4 trường hợp + khác target không bao giờ báo.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Proposal } from "@/lib/types";

import { findConflicts, inFlightFor, proposalKey } from "./conflicts";

const base = mocks.incidentById["inc-7f3a9c21d0"].proposals[0] as Proposal;
const NOW = Date.parse("2026-11-20T02:00:00Z");
const FUTURE = "2026-11-20T02:10:00Z";
const mk = (id: string, over: Partial<Proposal>): Proposal => ({ ...base, id, status: "pending", expires_at: FUTURE, ...over });

describe("findConflicts", () => {
  it("duplicate: same key, same action and replicas", () => {
    const a = mk("p_a", { action: "rollout_restart", target: "paymentservice", replicas: null });
    const b = mk("p_b", { action: "rollout_restart", target: "paymentservice", replicas: null });
    const m = findConflicts([a, b], NOW);
    expect(m.get("p_a")).toEqual([{ kind: "duplicate", other: b }]);
    expect(m.get("p_b")).toEqual([{ kind: "duplicate", other: a }]);
  });

  it("G5-27: undo to the same revision is a duplicate, to another revision a conflict", () => {
    const a = mk("p_a", { action: "rollout_undo", target: "productcatalogservice", replicas: null, revision: 6 });
    const b = mk("p_b", { action: "rollout_undo", target: "productcatalogservice", replicas: null, revision: 6 });
    const c = mk("p_c", { action: "rollout_undo", target: "productcatalogservice", replicas: null, revision: 5 });
    expect(findConflicts([a, b], NOW).get("p_a")?.[0].kind).toBe("duplicate");
    expect(findConflicts([a, c], NOW).get("p_a")?.[0].kind).toBe("conflict");
  });

  it("conflict: restart vs scale on the same Deployment", () => {
    const a = mk("p_a", { action: "rollout_restart", target: "paymentservice", replicas: null });
    const b = mk("p_b", { action: "scale", target: "paymentservice", replicas: 2 });
    expect(findConflicts([a, b], NOW).get("p_a")?.[0].kind).toBe("conflict");
  });

  it("conflict: scale→2 vs scale→3", () => {
    const a = mk("p_a", { action: "scale", target: "cartservice", replicas: 2 });
    const b = mk("p_b", { action: "scale", target: "cartservice", replicas: 3 });
    expect(findConflicts([a, b], NOW).get("p_b")?.[0].kind).toBe("conflict");
  });

  it("delete_pod: same pod is a duplicate, different pods conflict", () => {
    const a = mk("p_a", { action: "delete_pod", target: "paymentservice", replicas: null, pod: "paymentservice-x-1" });
    const b = mk("p_b", { action: "delete_pod", target: "paymentservice", replicas: null, pod: "paymentservice-x-1" });
    const c = mk("p_c", { action: "delete_pod", target: "paymentservice", replicas: null, pod: "paymentservice-x-2" });
    expect(findConflicts([a, b], NOW).get("p_a")?.[0].kind).toBe("duplicate");
    expect(findConflicts([a, c], NOW).get("p_a")?.[0].kind).toBe("conflict");
  });

  it("different targets never conflict; exact match only (no case folding)", () => {
    const a = mk("p_a", { target: "paymentservice" });
    const b = mk("p_b", { target: "cartservice" });
    const c = mk("p_c", { target: "PaymentService" });
    expect(findConflicts([a, b, c], NOW).size).toBe(0);
    expect(proposalKey(a)).toBe("boutique/paymentservice");
  });

  it("ignores non-pending and expired-by-time proposals", () => {
    const a = mk("p_a", { target: "paymentservice" });
    const draft = mk("p_d", { target: "paymentservice", status: "draft" });
    const stale = mk("p_s", { target: "paymentservice", expires_at: "2026-11-20T01:00:00Z" });
    expect(findConflicts([a, draft, stale], NOW).size).toBe(0);
  });
});

describe("inFlightFor", () => {
  it("finds executing proposals on the same key", () => {
    const a = mk("p_a", { target: "paymentservice" });
    const run = mk("p_x", { target: "paymentservice", status: "executing" });
    const other = mk("p_y", { target: "cartservice", status: "executing" });
    expect(inFlightFor(a, [a, run, other]).map((p) => p.id)).toEqual(["p_x"]);
  });
});
