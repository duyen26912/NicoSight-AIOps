// Hệ thống badge thống nhất: cùng trạng thái → cùng icon + màu ở mọi nơi; Uncertain không dùng màu cam / vàng;
// khung chung thật sự ghi đè cỡ mặc định của Badge gốc (h-5, bo viên thuốc, icon 12px).
import { describe, expect, it } from "vitest";

import { badgeVariants } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

import {
  BADGE_BASE,
  CONFIDENCE_ICON,
  PROPOSAL_STATUS_ICON,
  PROPOSAL_STATUS_ICON_CLASS,
  SEVERITY_ICON,
  STATUS_ICON,
  STATUS_ICON_CLASS,
} from "./incident-badges";
import { CONFIDENCE_CLASS, PROPOSAL_STATUS_CLASS, STATUS_CLASS } from "./incident-display";

describe("badge system", () => {
  it("same state, same icon and colour across Incident status, Proposal status and Confidence", () => {
    expect(PROPOSAL_STATUS_ICON.pending).toBe(STATUS_ICON.awaiting_approval);
    expect(PROPOSAL_STATUS_CLASS.pending).toBe(STATUS_CLASS.awaiting_approval);
    expect(PROPOSAL_STATUS_ICON.executed).toBe(STATUS_ICON.resolved);
    expect(PROPOSAL_STATUS_ICON.expired).toBe(STATUS_ICON.expired);
    // Resolved / Executed: cùng icon, vòng tròn tô đặc + dấu tick màu nền.
    expect(STATUS_ICON_CLASS.resolved).toContain("fill-current");
    expect(PROPOSAL_STATUS_ICON_CLASS.executed).toBe(STATUS_ICON_CLASS.resolved);
    // Uncertain: trạng thái incident dùng đúng icon + màu của Confidence Uncertain (circle-help, xám).
    expect(STATUS_ICON.uncertain).toBe(CONFIDENCE_ICON.uncertain.icon);
    expect(STATUS_CLASS.uncertain).toBe(CONFIDENCE_CLASS.uncertain);
  });

  it("Confidence colours: High green, Medium orange, Uncertain grey", () => {
    expect(CONFIDENCE_CLASS.high).toContain("text-success");
    expect(CONFIDENCE_CLASS.medium).toContain("text-high");
    expect(CONFIDENCE_CLASS.uncertain).toContain("text-muted-foreground");
  });

  it("status Uncertain is grey (not the orange of Error nor the amber of Warning)", () => {
    expect(STATUS_CLASS.uncertain).toContain("text-muted-foreground");
    expect(STATUS_CLASS.uncertain).not.toMatch(/warning|high/);
    expect(CONFIDENCE_CLASS.medium).not.toBe(CONFIDENCE_CLASS.uncertain);
  });

  it("every severity / confidence level has a distinct icon (not colour alone)", () => {
    expect(new Set(Object.values(SEVERITY_ICON)).size).toBe(4);
    // Confidence: circle-check / circle-minus / circle-help — 3 icon khác nhau, đều outline.
    expect(new Set(Object.values(CONFIDENCE_ICON).map((c) => c.icon)).size).toBe(3);
    expect(Object.values(CONFIDENCE_ICON).every((c) => !c.filled)).toBe(true);
  });

  it("the shared frame overrides the base Badge size, radius and icon size", () => {
    const cls = cn(badgeVariants({ variant: "outline" }), BADGE_BASE).split(" ");
    expect(cls).toContain("h-6");
    expect(cls).not.toContain("h-5");
    expect(cls).toContain("rounded-md");
    expect(cls).not.toContain("rounded-4xl");
    expect(cls).toContain("gap-1.5");
    expect(cls).toContain("[&>svg]:size-3.5!");
    expect(cls).not.toContain("[&>svg]:size-3!");
  });
});
