// Thẻ tóm tắt, lượng sự kiện theo thời gian, CSV của màn Audit log.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { AuditRecord } from "@/lib/types";

import { bucketSize, summarize, toCsv, volume } from "./insights";

const base = mocks.audit.items[0] as AuditRecord;
const rec = (id: number, at: string, over: Partial<AuditRecord> = {}): AuditRecord => ({ ...base, id, at, ...over });

describe("summarize", () => {
  it("counts total, blocked, error and successful approvals", () => {
    const s = summarize([
      rec(1, "2026-11-20T01:00:00Z", { outcome: "ok", action: "proposal.approve" }),
      rec(2, "2026-11-20T01:01:00Z", { outcome: "blocked", action: "proposal.approve" }),
      rec(3, "2026-11-20T01:02:00Z", { outcome: "error", action: "executor.run" }),
      rec(4, "2026-11-20T01:03:00Z", { outcome: "ok", action: "auth.login" }),
    ]);
    expect(s).toEqual({ total: 4, blocked: 1, error: 1, approvals: 1 });
  });
});

describe("volume", () => {
  it("picks the bucket size from the span", () => {
    expect(bucketSize(60 * 60_000)).toBe(5 * 60_000);
    expect(bucketSize(24 * 3_600_000)).toBe(3_600_000);
    expect(bucketSize(10 * 86_400_000)).toBe(86_400_000);
  });

  it("stacks outcomes per bucket and keeps every record", () => {
    const rows = [
      rec(1, "2026-11-20T01:00:00Z", { outcome: "ok" }),
      rec(2, "2026-11-20T01:02:00Z", { outcome: "blocked" }),
      rec(3, "2026-11-20T01:31:00Z", { outcome: "error" }),
    ];
    const v = volume(rows);
    expect(v.reduce((n, b) => n + b.ok + b.blocked + b.error, 0)).toBe(3);
    expect(v[0]).toMatchObject({ ok: 1, blocked: 1, error: 0 });
    expect(v.every((b) => b.end - b.start === 5 * 60_000)).toBe(true);
    expect(volume([])).toEqual([]);
  });
});

describe("toCsv", () => {
  it("header + one line per record, quoting commas / quotes", () => {
    const csv = toCsv([rec(7, "2026-11-20T01:00:00Z", { actor: "sre1", action: "proposal.reject", target: 'p_1,"x"', outcome: "ok" })]);
    const [header, line] = csv.split("\r\n");
    expect(header.startsWith("ID,Thời gian (ISO),Người thực hiện")).toBe(true);
    expect(line.startsWith("7,2026-11-20T01:00:00Z,sre1,")).toBe(true);
    expect(line).toContain('"p_1,""x"""');
  });
});
