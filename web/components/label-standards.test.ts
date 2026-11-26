// Spec F5 (PR1): nhãn enum đúng giá trị backend, không P1–P4 / "High" / "Medium" cho severity, --critical ≠ --destructive.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

import * as display from "@/components/incident-display";
import {
  CONFIDENCE_LABEL,
  PROPOSAL_STATUS_LABEL,
  SEVERITY_CLASS,
  SEVERITY_LABEL,
  SEVERITY_SOFT_CLASS,
  SEVERITY_TEXT_CLASS,
  STATUS_LABEL,
} from "@/components/incident-display";

const WEB = join(__dirname, "..");

// Enum backend (src/models/incident.py, proposal.py, rca.py) — chép tay để test bắt lệch khi một bên đổi.
const SEVERITY = ["critical", "error", "warning", "info"];
const INCIDENT_STATUS = ["new", "diagnosing", "uncertain", "awaiting_approval", "executing", "resolved", "rejected", "expired", "failed"];
const PROPOSAL_STATUS = ["draft", "pending", "executing", "executed", "rejected", "expired", "rolled_back", "escalated"];
const CONFIDENCE = ["high", "medium", "uncertain"];

describe("label maps cover exactly the backend enums", () => {
  it.each([
    ["SEVERITY_LABEL", SEVERITY_LABEL, SEVERITY],
    ["SEVERITY_CLASS", SEVERITY_CLASS, SEVERITY],
    ["SEVERITY_SOFT_CLASS", SEVERITY_SOFT_CLASS, SEVERITY],
    ["SEVERITY_TEXT_CLASS", SEVERITY_TEXT_CLASS, SEVERITY],
    ["STATUS_LABEL", STATUS_LABEL, INCIDENT_STATUS],
    ["PROPOSAL_STATUS_LABEL", PROPOSAL_STATUS_LABEL, PROPOSAL_STATUS],
    ["CONFIDENCE_LABEL", CONFIDENCE_LABEL, CONFIDENCE],
  ])("%s", (_name, map, values) => {
    expect(Object.keys(map).sort()).toEqual([...values].sort());
  });
});

describe("severity labels (D6)", () => {
  it("are exactly Critical / Error / Warning / Info", () => {
    expect(SEVERITY_LABEL).toEqual({ critical: "Critical", error: "Error", warning: "Warning", info: "Info" });
  });

  it("no priority map is exported any more", () => {
    expect(Object.keys(display).filter((k) => k.startsWith("PRIORITY"))).toEqual([]);
  });
});

describe("enum labels are English backend terms", () => {
  it("incident status", () => {
    expect(STATUS_LABEL.awaiting_approval).toBe("Awaiting approval");
    expect(Object.values(STATUS_LABEL)).toEqual([
      "New", "Diagnosing", "Uncertain", "Awaiting approval", "Executing", "Resolved", "Rejected", "Expired", "Failed",
    ]);
  });

  it("proposal status", () => {
    expect(Object.values(PROPOSAL_STATUS_LABEL)).toEqual([
      "Draft", "Pending", "Executing", "Executed", "Rejected", "Expired", "Rolled back", "Escalated",
    ]);
  });

  it("confidence (no fixed 3/3 ratio)", () => {
    expect(CONFIDENCE_LABEL).toEqual({ high: "High", medium: "Medium", uncertain: "Uncertain" });
  });

  it("confidence card shows the English label with a Vietnamese gloss", () => {
    expect(display.confidenceWithGloss("medium")).toBe("Medium (Trung bình)");
    expect(display.confidenceWithGloss("high")).toBe("High (Cao)");
    expect(display.confidenceWithGloss("uncertain")).toBe("Uncertain (Không chắc)");
  });
});

// ---------- quét mã nguồn (AC F5.1 / F5.3) ----------

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return sourceFiles(p);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.ts$/.test(name) ? [p] : [];
  });
}

const SOURCES = ["app", "components"].flatMap((d) => sourceFiles(join(WEB, d)));

describe("source scan: web/app + web/components", () => {
  it("has no P1–P4 priority labels", () => {
    const hits = SOURCES.filter((f) => /["'`>]\s*P[1-4]\s*["'`<]|PRIORITY_(LABEL|CLASS)/.test(readFileSync(f, "utf8")));
    expect(hits.map((f) => relative(WEB, f))).toEqual([]);
  });

  it('has no "High" / "Medium" severity label strings', () => {
    // Confidence "Medium" chỉ được nằm trong CONFIDENCE_LABEL; "High" không còn là nhãn severity.
    const offenders = SOURCES.flatMap((f) => {
      const text = readFileSync(f, "utf8");
      const lines = text.split("\n").filter((l) => /(error|warning)\s*:\s*["'](High|Medium)["']/.test(l));
      return lines.map((l) => `${relative(WEB, f)}: ${l.trim()}`);
    });
    expect(offenders).toEqual([]);
  });

  it("--critical differs from --destructive in light and dark themes", () => {
    const css = readFileSync(join(WEB, "app", "globals.css"), "utf8");
    const block = (sel: string) => css.slice(css.indexOf(`${sel} {`), css.indexOf("}", css.indexOf(`${sel} {`)));
    for (const sel of [":root", ".dark"]) {
      const b = block(sel);
      const critical = /--critical:\s*([^;]+);/.exec(b)?.[1];
      const destructive = /--destructive:\s*([^;]+);/.exec(b)?.[1];
      expect(critical, `${sel} --critical`).toBeTruthy();
      expect(destructive, `${sel} --destructive`).toBeTruthy();
      expect(critical).not.toBe(destructive);
    }
  });
});
