// Kiểm tra trước khi duyệt: soi luật backend, không bao giờ tự kết luận "policy passed".
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Proposal, User } from "@/lib/types";

import { preChecks } from "./prechecks";

const p = { ...(mocks.incidentById["inc-7f3a9c21d0"].proposals[0] as Proposal), requester: "sre1", expires_at: "2026-11-20T02:10:00Z" };
const NOW = Date.parse("2026-11-20T02:00:00Z");
const lead: User = { username: "lead1", role: "lead", display_name: "Lead 1" };
const sre: User = { username: "sre1", role: "sre", display_name: "SRE 1" };
const state = (checks: ReturnType<typeof preChecks>) => Object.fromEntries(checks.map((c) => [c.id, c.state]));

describe("preChecks", () => {
  it("lead ≠ requester, in time, dry-run ok, allowlisted → all ok", () => {
    expect(state(preChecks({ ...p, dry_run: { ok: true, output: "" } }, lead, NOW))).toEqual({
      role: "ok", sod: "ok", expiry: "ok", dry_run: "ok", allowlist: "ok",
    });
  });

  it("the requester themself fails role and SoD", () => {
    const s = state(preChecks(p, sre, NOW));
    expect(s.role).toBe("fail");
    expect(s.sod).toBe("fail");
  });

  it("expired by time, failed dry-run, scale out of range", () => {
    const s = state(
      preChecks({ ...p, action: "scale", replicas: 5, dry_run: { ok: false, output: "x" } }, lead, Date.parse("2026-11-20T03:00:00Z")),
    );
    expect(s).toMatchObject({ expiry: "fail", dry_run: "fail", allowlist: "fail" });
  });

  it("unknown (not ok) when data is missing", () => {
    const s = state(preChecks({ ...p, requester: null, dry_run: null, expires_at: null }, null, NOW));
    expect(s).toMatchObject({ role: "unknown", sod: "unknown", expiry: "unknown", dry_run: "unknown" });
  });

  it("G4-16: delete_pod needs exactly one pod; protected targets fail", () => {
    const allow = (over: Partial<Proposal>) => preChecks({ ...p, replicas: null, ...over }, lead, NOW).find((c) => c.id === "allowlist")!;
    expect(allow({ action: "delete_pod", target: "paymentservice", pod: "paymentservice-7d4f9c-aaaaa" })).toMatchObject({
      state: "ok",
      note: "xoá 1 pod (paymentservice-7d4f9c-aaaaa) · namespace boutique",
    });
    expect(allow({ action: "delete_pod", target: "paymentservice", pod: null }).state).toBe("fail");
    expect(allow({ action: "delete_pod", target: "redis-cart", pod: "redis-cart-1-a" }).state).toBe("fail");
    expect(allow({ action: "scale", target: "redis-cart", replicas: 2 }).state).toBe("fail");
    expect(allow({ action: "rollout_restart", target: "loadgenerator" }).state).toBe("fail");
    expect(allow({ action: "rollout_restart", target: "redis-cart" }).state).toBe("ok"); // restart vẫn được, qua HITL
  });

  it("G5-27: rollout_undo needs a pinned backwards revision; loadgenerator forbidden", () => {
    const allow = (over: Partial<Proposal>) => preChecks({ ...p, replicas: null, ...over }, lead, NOW).find((c) => c.id === "allowlist")!;
    expect(allow({ action: "rollout_undo", target: "productcatalogservice", from_revision: 7, revision: 6 })).toMatchObject({
      state: "ok",
      note: "rollout undo revision 7 → 6 · namespace boutique",
    });
    expect(allow({ action: "rollout_undo", target: "productcatalogservice", from_revision: null, revision: null }).state).toBe("fail");
    expect(allow({ action: "rollout_undo", target: "productcatalogservice", from_revision: 6, revision: 7 }).state).toBe("fail");
    expect(allow({ action: "rollout_undo", target: "loadgenerator", from_revision: 3, revision: 2 }).state).toBe("fail");
  });
});
