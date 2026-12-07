// G5-20: incident "đã xác định nguyên nhân, không có thao tác an toàn" (rca.no_action) — nhãn status, câu panel đề xuất,
// khung no_action (agent / system), RCA cũ không có trường, thông báo.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { NoActionBox } from "@/app/incidents/[id]/rca-panel";
import { emptyProposalMessage, needsHumanAction, NEEDS_HUMAN_LABEL, NO_ACTION_REASON_LABEL } from "@/components/incident-display";
import { StatusBadge } from "@/components/incident-badges";
import { deriveNotifications } from "@/lib/notifications";
import { mocks } from "@/lib/mocks";
import type { Incident, NoAction, NoActionReason, RCAResult } from "@/lib/types";

const detail = mocks.incidentById["inc-5d7e9f1a3b"];
const noAction = detail.rca!.no_action as NoAction;
const withNoAction = (n: Partial<NoAction>): RCAResult => ({ ...detail.rca!, no_action: { ...noAction, ...n } });
const html = (rca: RCAResult) => renderToStaticMarkup(createElement(NoActionBox, { rca }));

describe("needsHumanAction", () => {
  it("is true for uncertain + rca.no_action, false for uncertain without it", () => {
    expect(needsHumanAction(detail)).toBe(true);
    expect(needsHumanAction({ ...detail, rca: { ...detail.rca!, no_action: null } })).toBe(false);
    expect(needsHumanAction(mocks.incidentById["inc-c41d0e9b52"])).toBe(false); // uncertain thật: không có no_action
  });

  it("works on list items without rca: uncertain status with high / medium confidence", () => {
    expect(needsHumanAction({ status: "uncertain", confidence: "medium" })).toBe(true);
    expect(needsHumanAction({ status: "uncertain", confidence: "high" })).toBe(true);
    expect(needsHumanAction({ status: "uncertain", confidence: "uncertain" })).toBe(false);
    expect(needsHumanAction({ status: "uncertain", confidence: null })).toBe(false);
  });

  it("never applies to other statuses", () => {
    expect(needsHumanAction({ status: "resolved", confidence: "high", rca: { no_action: noAction } })).toBe(false);
  });

  it("treats an old RCA without the field as null", () => {
    const old = { ...detail.rca! } as Partial<RCAResult>;
    delete old.no_action;
    expect(needsHumanAction({ ...detail, rca: old as RCAResult })).toBe(false);
  });
});

describe("StatusBadge", () => {
  it("shows 'Cần người xử lý' instead of 'Không chắc' for no_action, plain status otherwise", () => {
    const a = renderToStaticMarkup(createElement(StatusBadge, { status: "uncertain", needsHuman: true }));
    expect(a).toContain(NEEDS_HUMAN_LABEL);
    expect(a).not.toContain("Không chắc");
    expect(renderToStaticMarkup(createElement(StatusBadge, { status: "uncertain" }))).toContain("Không chắc");
    expect(renderToStaticMarkup(createElement(StatusBadge, { status: "resolved", needsHuman: true }))).not.toContain(NEEDS_HUMAN_LABEL);
  });
});

describe("emptyProposalMessage", () => {
  it("names the no_action reason and keeps the self-create hint", () => {
    const msg = emptyProposalMessage(detail.rca);
    expect(msg).toContain(NO_ACTION_REASON_LABEL.network_path);
    expect(msg).toContain("SRE có thể tự tạo đề xuất");
  });

  it("keeps the older sentences for uncertain, plain RCA and no RCA", () => {
    expect(emptyProposalMessage({ confidence: "uncertain", no_action: null })).toMatch(/không chắc/);
    expect(emptyProposalMessage({ confidence: "uncertain", no_action: null, uncertain_reason: "path_invalid" })).toContain(
      "AI không chắc (Đường lan truyền không khớp topology)",
    );
    expect(emptyProposalMessage({ confidence: "high" })).toBe("Chưa có đề xuất cho incident này.");
    expect(emptyProposalMessage(null)).toMatch(/Agent sẽ tạo bản nháp/);
  });
});

describe("NoActionBox", () => {
  it("renders reason, explanation, steps and handoff for an agent source, no system note", () => {
    const out = html(detail.rca!);
    expect(out).toContain("Đã xác định nguyên nhân");
    expect(out).toContain("Không có thao tác an toàn trong allowlist");
    expect(out).toContain(noAction.explanation.slice(0, 30));
    for (const step of noAction.suggested_steps) expect(out).toContain(step.slice(0, 20));
    expect(out).toContain("Chuyển cho:");
    expect(out).toContain(noAction.handoff!);
    expect(out).not.toContain("Hệ thống chặn / lọc");
  });

  it("adds a small note when the source is the system, and omits handoff when null", () => {
    const out = html(withNoAction({ source: "system", handoff: null }));
    expect(out).toContain("Hệ thống chặn / lọc");
    expect(out).not.toContain("Chuyển cho:");
  });

  it("uses info tone, not the warning style of 'Không chắc'; renders nothing without no_action", () => {
    expect(html(detail.rca!)).toContain("border-info/30");
    expect(html(detail.rca!)).not.toContain("warning");
    expect(html({ ...detail.rca!, no_action: null })).toBe("");
  });

  it("has a Vietnamese label for all 6 reasons", () => {
    const reasons: NoActionReason[] = ["no_safe_action", "network_path", "external_dependency", "protected_target", "policy_blocked", "rejected_before"];
    for (const r of reasons) expect(html(withNoAction({ reason: r }))).toContain(NO_ACTION_REASON_LABEL[r].slice(0, 15));
  });
});

describe("notifications and mock list", () => {
  const list = mocks.incidents;

  it("the mock list includes the no_action incident as a summary without rca", () => {
    const inc = list.find((i) => i.id === "inc-5d7e9f1a3b") as Incident;
    expect(inc).toBeTruthy();
    expect("rca" in inc).toBe(false);
    expect(needsHumanAction(inc)).toBe(true);
  });

  it("derives a 'Cần người xử lý' notification, other uncertain ones keep the old title", () => {
    const items = deriveNotifications(list);
    const human = items.find((n) => n.id.startsWith("inc-5d7e9f1a3b"));
    expect(human).toMatchObject({ kind: "needs_human", title: NEEDS_HUMAN_LABEL });
    const plain = items.find((n) => n.kind === "uncertain");
    expect(plain?.title).toBe("Chẩn đoán chưa chắc chắn");
  });
});
