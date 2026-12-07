import { describe, expect, it } from "vitest";

import { actionSentence, FAULT_TYPE_LABEL, kubectlCommand } from "@/components/incident-display";
import { mocks } from "@/lib/mocks";
import type { IncidentDetail, Proposal } from "@/lib/types";

import { durationLabel, FAULT_PLAIN, incidentProgress, prometheusGap, recoveries, reviewStep, type ProgressStepKey } from "./progress";

const clone = (d: IncidentDetail): IncidentDetail => JSON.parse(JSON.stringify(d));
const pending = () => clone(mocks.incidentById["inc-7f3a9c21d0"]);
const draft = () => clone(mocks.incidentById["inc-2b8e44f1a7"]);
const uncertain = () => clone(mocks.incidentById["inc-c41d0e9b52"]);
const noAction = () => clone(mocks.incidentById["inc-5d7e9f1a3b"]);
const resolved = () => clone(mocks.incidentById["inc-9a0b1c2d3e"]);

const states = (d: IncidentDetail) => Object.fromEntries(incidentProgress(d).steps.map((s) => [s.key, s.state]));
const note = (d: IncidentDetail, k: ProgressStepKey) => incidentProgress(d).steps.find((s) => s.key === k)?.note;
const ai = (d: IncidentDetail, k: ProgressStepKey) => incidentProgress(d).steps.find((s) => s.key === k)?.ai;

function withProposal(d: IncidentDetail, patch: Partial<Proposal>): IncidentDetail {
  d.proposals = [{ ...d.proposals[0], ...patch }];
  return d;
}

describe("incidentProgress", () => {
  it("chờ Team Lead duyệt: 3 bước xong, đang ở Duyệt", () => {
    const d = pending();
    expect(states(d)).toEqual({ detect: "done", diagnose: "done", propose: "done", approve: "current", remediate: "todo", review: "todo" });
    const pr = incidentProgress(d);
    expect(pr.focus).toBe("approve");
    expect(pr.outcome).toBe("active");
    expect(pr.steps[0].note).toBe("Gom 3 alert thành 1 incident");
    expect(note(d, "diagnose")).toBe("paymentservice · rò rỉ / thiếu bộ nhớ");
    expect(note(d, "propose")).toBe("Khởi động lại paymentservice");
    expect(note(d, "approve")).toContain("sre1 đã gửi");
  });

  it("bản nháp: Duyệt = chờ gửi duyệt", () => {
    const d = draft();
    expect(states(d).approve).toBe("current");
    expect(note(d, "approve")).toMatch(/gửi duyệt/);
  });

  it("đang chẩn đoán: chưa có rca", () => {
    const d = pending();
    d.rca = null;
    d.proposals = [];
    d.status = "diagnosing";
    expect(states(d)).toEqual({ detect: "done", diagnose: "current", propose: "todo", approve: "todo", remediate: "todo", review: "todo" });
    expect(incidentProgress(d).focus).toBe("diagnose");
  });

  it("uncertain: dừng ở Chẩn đoán, cần SRE", () => {
    const d = uncertain();
    expect(states(d).diagnose).toBe("attention");
    expect(states(d).propose).toBe("todo");
    expect(incidentProgress(d).outcome).toBe("needs_human");
  });

  it("uncertain nhưng SRE đã tự tạo đề xuất: luồng đi tiếp", () => {
    const d = uncertain();
    d.proposals = [{ ...pending().proposals[0], incident_id: d.id, created_by: "sre2", status: "draft", requester: null }];
    expect(states(d).diagnose).toBe("done");
    expect(states(d).propose).toBe("override");
    expect(ai(d, "propose")).toBe("AI chưa kết luận (chưa đủ bằng chứng)");
    expect(note(d, "propose")).toBe("→ sre2 tự đề xuất: Khởi động lại paymentservice");
    expect(incidentProgress(d).focus).toBe("approve");
    expect(incidentProgress(d).override).toBe(true);
  });

  it("no_action: dừng ở Đề xuất", () => {
    const d = noAction();
    expect(states(d).diagnose).toBe("done");
    expect(states(d).propose).toBe("attention");
    expect(note(d, "propose")).toMatch(/^Không có thao tác an toàn/);
  });

  it("đề xuất do agent tạo: Đề xuất xanh, không có dòng AI riêng", () => {
    const pr = incidentProgress(pending());
    expect(pr.steps.find((s) => s.key === "propose")).toMatchObject({ state: "done", ai: null });
    expect(pr.override).toBe(false);
  });

  it("G6-15: AI no_action, SRE tự đề xuất rồi chạy xong → override + badge riêng", () => {
    const d = noAction();
    d.proposals = [
      {
        ...resolved().proposals[0],
        incident_id: d.id,
        target: "productcatalogservice",
        created_by: "sre1",
        requester: "sre1",
        approver: "lead1",
        status: "executed",
      },
    ];
    d.status = "resolved";
    d.resolved_at = "2026-11-20T03:50:00Z";
    const pr = incidentProgress(d);
    // review_status của fixture còn "not_ended" (trước khi đổi status) → không đoán: bước review để "chưa tới".
    expect(states(d)).toEqual({ detect: "done", diagnose: "done", propose: "override", approve: "done", remediate: "done", review: "todo" });
    expect(ai(d, "propose")).toBe("AI: không có thao tác an toàn · chuyển cho team platform / network");
    expect(note(d, "propose")).toBe("→ sre1 tự đề xuất: Khởi động lại productcatalogservice");
    expect(pr.outcome).toBe("resolved");
    expect(pr.override).toBe(true); // badge 1 "Đã xử lý" + badge 2 "SRE làm thay AI"
    expect(pr.focus).toBeNull();
  });

  it("G6-15: AI gợi ý khác thao tác SRE tự tạo → override, ghi gợi ý của AI", () => {
    const d = withProposal(pending(), { action: "scale", replicas: 3, previous_replicas: 1, created_by: "sre1" });
    expect(d.rca?.recommendation?.action).toBe("rollout_restart");
    expect(states(d).propose).toBe("override");
    expect(ai(d, "propose")).toBe("AI gợi ý: Khởi động lại paymentservice");
    expect(note(d, "propose")).toBe("→ sre1 tự đề xuất: Đổi paymentservice từ 1 lên 3 replica");
    expect(incidentProgress(d).override).toBe(true);
  });

  it("G6-15: SRE tự tạo đúng thao tác AI gợi ý → vẫn xanh, chỉ ghi người tạo", () => {
    const d = withProposal(pending(), { created_by: "sre1" });
    expect(states(d).propose).toBe("done");
    expect(ai(d, "propose")).toBeNull();
    expect(note(d, "propose")).toBe("Khởi động lại paymentservice · sre1 tạo theo gợi ý AI");
    expect(incidentProgress(d).override).toBe(false);
  });

  it("G6-15: alert tự hết trước khi chạy đề xuất của SRE → vẫn có badge SRE làm thay AI (SRE đã đề xuất thay AI)", () => {
    const d = noAction();
    d.proposals = [{ ...pending().proposals[0], incident_id: d.id, created_by: "sre1", status: "expired" }];
    d.status = "resolved";
    const pr = incidentProgress(d);
    expect(states(d).propose).toBe("override");
    expect(pr.outcome).toBe("resolved");
    expect(pr.override).toBe(true);
  });

  it("đang thực thi", () => {
    const d = withProposal(pending(), { status: "executing", approver: "lead1", decided_at: "2026-11-20T02:04:00Z" });
    d.status = "executing";
    expect(states(d)).toMatchObject({ approve: "done", remediate: "current" });
    expect(note(d, "approve")).toBe("lead1 duyệt");
  });

  it("đã xử lý bằng thao tác: mọi bước xử lý xong, post-mortem chờ review không đổi focus / badge", () => {
    const pr = incidentProgress(resolved());
    expect(pr.steps.filter((s) => s.key !== "review").every((s) => s.state === "done")).toBe(true);
    expect(states(resolved()).review).toBe("current"); // fixture: SRE đã lưu, in_review
    expect(pr.focus).toBeNull();
    expect(pr.outcome).toBe("resolved");
  });

  it("bị từ chối: Duyệt đỏ, kèm lý do", () => {
    const d = withProposal(pending(), { status: "rejected", approver: "lead1", reject_reason: "Đang deploy" });
    d.status = "rejected";
    expect(states(d).approve).toBe("failed");
    expect(note(d, "approve")).toBe("lead1 từ chối: Đang deploy");
    expect(incidentProgress(d).outcome).toBe("failed");
  });

  it("hết hạn: cần gửi duyệt lại", () => {
    const d = withProposal(pending(), { status: "expired" });
    d.status = "expired";
    expect(states(d).approve).toBe("attention");
  });

  it.each(["rolled_back", "escalated"] as const)("%s: Khắc phục thất bại", (status) => {
    const d = withProposal(pending(), { status, approver: "lead1" });
    d.status = "failed";
    expect(states(d)).toMatchObject({ approve: "done", remediate: "failed" });
    expect(incidentProgress(d).outcome).toBe("failed");
  });

  it("alert tự hết khi chưa có đề xuất: các bước sau bỏ qua", () => {
    const d = noAction();
    d.status = "resolved";
    expect(states(d)).toMatchObject({ propose: "skipped", approve: "skipped", remediate: "skipped" });
    expect(incidentProgress(d).outcome).toBe("resolved");
  });

  it("replay: dừng sau kết luận", () => {
    const d = pending();
    d.proposals = [];
    d.rca = { ...d.rca!, mode: "replay" };
    expect(states(d)).toMatchObject({ diagnose: "done", propose: "skipped", approve: "skipped", remediate: "skipped" });
  });
});

describe("actionSentence", () => {
  it("viết thao tác bằng lời thường", () => {
    const base = { target: "cartservice", replicas: null, previous_replicas: null };
    expect(actionSentence({ ...base, action: "rollout_restart" })).toBe("Khởi động lại cartservice");
    expect(actionSentence({ ...base, action: "scale", replicas: 3, previous_replicas: 1 })).toBe("Đổi cartservice từ 1 lên 3 replica");
    expect(actionSentence({ ...base, action: "delete_pod", pod: "cartservice-abc" })).toBe("Xoá pod cartservice-abc của cartservice để tạo lại");
    expect(actionSentence({ ...base, action: "rollout_undo", revision: 4 })).toBe("Quay cartservice về bản trước (revision 4)");
  });
});

describe("FAULT_PLAIN", () => {
  it("phủ đúng enum fault_type", () => {
    expect(Object.keys(FAULT_PLAIN).sort()).toEqual(Object.keys(FAULT_TYPE_LABEL).sort());
  });
});

describe("recoveries", () => {
  it("đỉnh sau alert → hiện tại, chỉ tín hiệu thật sự lệch", () => {
    const r = recoveries(mocks.incidentContext);
    expect(r.length).toBeGreaterThan(0);
    for (const x of r) {
      expect(x.label).toMatch(/·/);
      expect(x.peak).not.toBe("—");
    }
  });

  it("không có bối cảnh → rỗng", () => {
    expect(recoveries(null)).toEqual([]);
  });

  it("G6-17: incident thật — nền, lúc đỉnh, lúc đo giá trị cuối, chuỗi gốc để dựng link", () => {
    const [r] = recoveries(mocks.contextById["inc-016e3985a6"]);
    expect(r).toMatchObject({ label: "Latency p99 · frontend", peak: "24.1 s", now: "46 ms", backToBaseline: true, baseline: "44 ms" });
    expect(r.peakAt).toMatch(/^2026-12-06T15:/);
    expect(r.nowAt).toBe("2026-12-06T15:29:45Z");
    expect(r.series.query).toContain("aiops:service_latency_p99_seconds");
  });
});

describe("durationLabel", () => {
  it("giây / phút", () => {
    expect(durationLabel("2026-11-20T02:00:00Z", "2026-11-20T02:00:38Z")).toBe("38 s");
    expect(durationLabel("2026-11-20T02:00:00Z", "2026-11-20T02:02:05Z")).toBe("2 phút 5 s");
    expect(durationLabel(null, "2026-11-20T02:00:00Z")).toBeNull();
  });
});

describe("kubectlCommand", () => {
  const base = { target: "cartservice", replicas: null, namespace: "boutique" };
  it("lệnh kubectl tương đương, có namespace", () => {
    expect(kubectlCommand({ ...base, action: "rollout_restart" })).toBe("kubectl -n boutique rollout restart deployment/cartservice");
    expect(kubectlCommand({ ...base, action: "scale", replicas: 2 })).toBe("kubectl -n boutique scale deployment/cartservice --replicas=2");
    expect(kubectlCommand({ ...base, action: "delete_pod", pod: "cartservice-abc" })).toBe("kubectl -n boutique delete pod/cartservice-abc");
    expect(kubectlCommand({ ...base, action: "rollout_undo", revision: 4 })).toBe("kubectl -n boutique rollout undo deployment/cartservice --to-revision=4");
  });

  it("thiếu thông tin → null (không bịa lệnh)", () => {
    expect(kubectlCommand({ ...base, action: "delete_pod", pod: null })).toBeNull();
    expect(kubectlCommand({ ...base, action: "scale" })).toBeNull();
  });
});

describe("bước Post-mortem / Review (G6-10)", () => {
  const ev = (kind: string, at: string) => ({ at, kind, message: kind, alert_id: null });
  const step = (d: IncidentDetail) => reviewStep(d);

  it("là bước thứ 6, sau Khắc phục", () => {
    expect(incidentProgress(pending()).steps.map((s) => s.key)).toEqual(["detect", "diagnose", "propose", "approve", "remediate", "review"]);
  });

  it("incident chưa kết thúc: chưa tới", () => {
    expect(step(pending())).toMatchObject({ state: "todo", note: null, at: null });
  });

  it("chờ SRE viết: cần SRE, nhưng không thành bước hiện tại / không đổi badge", () => {
    const d = resolved();
    d.review_status = "pending";
    expect(step(d)).toMatchObject({ state: "attention", note: "Cần post-mortem · chờ SRE viết và lưu" });
    expect(incidentProgress(d).focus).toBeNull();
    expect(incidentProgress(d).outcome).toBe("resolved");
  });

  it("chờ review: mốc là lần lưu gần nhất; sau khi mở lại thì ghi mở lại", () => {
    const d = resolved();
    d.timeline.push(ev("postmortem_saved", "2026-11-20T02:00:00Z"), ev("postmortem_saved", "2026-11-20T02:30:00Z"));
    expect(step(d)).toMatchObject({ state: "current", at: "2026-11-20T02:30:00Z", note: "SRE đã lưu · chờ Team Lead review" });
    d.timeline.push(ev("review_closed", "2026-11-20T03:00:00Z"), ev("review_reopened", "2026-11-20T03:10:00Z"));
    expect(step(d)).toMatchObject({ state: "current", at: "2026-11-20T03:10:00Z", note: "Team Lead mở lại · chờ review" });
  });

  it("bị trả lại: cần SRE sửa; đã đóng: xong, mốc là lần đóng", () => {
    const d = resolved();
    d.review_status = "changes_requested";
    d.timeline.push(ev("review_returned", "2026-11-20T02:40:00Z"));
    expect(step(d)).toMatchObject({ state: "attention", at: "2026-11-20T02:40:00Z" });
    d.review_status = "closed";
    d.timeline.push(ev("review_closed", "2026-11-20T03:00:00Z"));
    expect(step(d)).toMatchObject({ state: "done", at: "2026-11-20T03:00:00Z", note: "Team Lead đã duyệt & đóng post-mortem" });
    d.review_status = "not_required";
    expect(step(d)).toMatchObject({ state: "done", note: "Không cần post-mortem" });
    d.timeline.push(ev("review_waived", "2026-11-20T03:30:00Z"));
    expect(step(d)).toMatchObject({ state: "done", at: "2026-11-20T03:30:00Z", note: "Team Lead đóng, không cần post-mortem" });
  });

  it("incident thất bại vẫn có review; outcome chỉ tính các bước xử lý", () => {
    const d = withProposal(pending(), { status: "rolled_back", approver: "lead1" });
    d.status = "failed";
    d.review_status = "changes_requested";
    expect(states(d)).toMatchObject({ remediate: "failed", review: "attention" });
    expect(incidentProgress(d).outcome).toBe("failed");
    expect(incidentProgress(d).focus).toBe("remediate");
  });

  it("backend không gửi review_status: không đoán", () => {
    const d = resolved();
    d.review_status = null;
    expect(step(d)).toMatchObject({ state: "todo", note: "Chưa có trạng thái review" });
  });
});

describe("prometheusGap", () => {
  const ctx = () => JSON.parse(JSON.stringify(mocks.incidentContext)) as NonNullable<Parameters<typeof prometheusGap>[0]>;

  it("đọc được Prometheus → null", () => {
    expect(prometheusGap(ctx(), null)).toBeNull();
    expect(prometheusGap(null, null)).toBeNull();
  });

  it("/context lỗi hẳn → nêu lỗi tải", () => {
    expect(prometheusGap(null, "backend không phản hồi")).toBe("Không đọc được Prometheus: backend không phản hồi");
  });

  it("Prometheus lỗi trong độ phủ → nêu detail", () => {
    const c = ctx();
    c.partial = true;
    c.coverage = [{ source: "prometheus", ok: false, detail: "ngoài thời gian giữ dữ liệu (3 ngày)" }, ...c.coverage.filter((x) => x.source !== "prometheus")];
    expect(prometheusGap(c, null)).toBe("Không đọc được Prometheus: ngoài thời gian giữ dữ liệu (3 ngày)");
  });
});
