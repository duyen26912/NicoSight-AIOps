import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { IncidentDetail } from "@/lib/types";

import {
  chatChips,
  chatWindow,
  chipQuestion,
  incidentChips,
  TRACE_CHIP,
  citedEvidence,
  formatSignal,
  headline,
  incidentChatKey,
  nextStep,
  signalWithBaseline,
  topEvidence,
  verdictFor,
  whyNotTop,
  worstImpact,
} from "./overview";

const pending = mocks.incidentById["inc-7f3a9c21d0"];
const ctx = mocks.incidentContext;
const clone = (d: IncidentDetail): IncidentDetail => JSON.parse(JSON.stringify(d));

describe("formatSignal", () => {
  it("định dạng theo đơn vị của tín hiệu", () => {
    expect(formatSignal("error_ratio", 0.061)).toBe("6.1%");
    expect(formatSignal("error_ratio", 0.004)).toBe("0.4%");
    expect(formatSignal("latency_p99_seconds", 0.24)).toBe("240 ms");
    expect(formatSignal("latency_p99_seconds", 1.84)).toBe("1.8 s");
    expect(formatSignal("request_rate", 44.2)).toBe("44 req/s");
    expect(formatSignal("request_rate", null)).toBe("—");
  });

  it("luôn kèm nền", () => {
    const s = ctx.impact.find((x) => x.signal === "error_ratio")!;
    expect(signalWithBaseline(s)).toMatch(/^\d+(\.\d+)?% \(nền 0\.4%\)$/);
    expect(signalWithBaseline({ ...s, baseline: null })).toContain("chưa có nền");
  });
});

describe("headline", () => {
  it("kết luận → ảnh hưởng người dùng, không LLM", () => {
    const h = headline(pending, ctx);
    expect(h.tone).toBe("critical");
    expect(h.title).toContain("paymentservice");
    // tín hiệu lệch mạnh nhất của service đầu vào (mock: latency lệch rất mạnh, lỗi lệch)
    expect(h.title).toMatch(/^paymentservice · mem .*→ frontend: latency p99 [\d.]+ s \(nền 240 ms\)$/);
    expect(h.sub).toContain("paymentservice → checkoutservice → frontend");
  });

  it("uncertain / chưa chẩn đoán / đã xử lý", () => {
    const u = clone(pending);
    u.rca!.confidence = "uncertain";
    u.rca!.root_cause = null;
    expect(headline(u, null).title).toMatch(/^Chưa đủ bằng chứng/);
    const n = { ...clone(pending), rca: null, status: "diagnosing" as const };
    expect(headline(n, null).title).toMatch(/^Đang chẩn đoán/);
    const r = { ...clone(pending), status: "resolved" as const };
    expect(headline(r, null)).toMatchObject({ tone: "success", title: expect.stringMatching(/^Đã xử lý: paymentservice/) });
  });

  it("không có ảnh hưởng lệch thì không bịa", () => {
    const calm = { ...ctx, impact: ctx.impact.map((s) => ({ ...s, level: 0 })) };
    expect(worstImpact(calm)).toBeNull();
    expect(headline(pending, calm).title).not.toContain("→");
  });
});

describe("top-5 và đã loại", () => {
  it("vì sao không phải hạng 1 lấy từ ruled_out", () => {
    const d = clone(pending);
    d.rca!.top5 = [
      { ...d.rca!.top5[1], rank: 1 },
      { ...d.rca!.top5[0], rank: 2 },
    ];
    const w = whyNotTop(d.rca);
    expect(w?.suspect.service).toBe("checkoutservice");
    expect(w?.reason).toContain("Lỗi chỉ ở lời gọi tới payment");
    expect(w?.evidenceIds).toEqual(["t-1"]);
    expect(whyNotTop(pending.rca)).toBeNull(); // hạng 1 = nguyên nhân gốc
  });

  it("kết luận của agent cho từng nghi phạm", () => {
    expect(verdictFor(pending.rca!, "paymentservice")).toEqual({ kind: "root" });
    expect(verdictFor(pending.rca!, "checkoutservice")).toMatchObject({ kind: "ruled_out" });
    expect(verdictFor(pending.rca!, "cartservice")).toEqual({ kind: "unchecked" });
  });
});

describe("bằng chứng", () => {
  it("3 cái mạnh nhất: service gốc trước, mỗi nguồn một cái", () => {
    const ev = topEvidence(pending.rca);
    expect(ev).toHaveLength(3);
    expect(ev[0].service).toBe("paymentservice");
    expect(new Set(ev.map((e) => e.source)).size).toBe(3);
    expect(topEvidence(null)).toEqual([]);
  });

  it("chỉ trích ID có thật, không trùng", () => {
    expect(citedEvidence("Lỗi [m-1], OOM [l-1] và lại [m-1]; [m-99] không có, [rb-02] là runbook", ["m-1", "l-1", "t-1"])).toEqual([
      "m-1",
      "l-1",
    ]);
  });
});

describe("chat", () => {
  it("chip theo trạng thái", () => {
    expect(chatChips(pending)[0]).toBe("Khởi động lại paymentservice có ảnh hưởng gì?");
    expect(chatChips({ ...clone(pending), status: "resolved" })[0]).toContain("post-mortem");
    const u = clone(pending);
    u.rca!.confidence = "uncertain";
    expect(chatChips(u)[0]).toBe("Vì sao agent chưa kết luận được?");
    expect(chatChips({ ...clone(pending), rca: null })).toHaveLength(2);
    expect(chatChips(pending)).toContain(TRACE_CHIP);
    expect(chatChips(u)).toContain(TRACE_CHIP);
  });

  // G6-17 H: chip đọc telemetry theo cửa sổ incident khi incident đã cũ / đã resolved.
  const alertAt = Date.parse("2026-11-20T01:59:00Z"); // alert sớm nhất của mock pending
  const at = (ms: number) => new Date(alertAt + ms * 60_000);

  it("cửa sổ chat = window_of của backend", () => {
    const w = chatWindow(pending, at(10));
    expect(w.alert.toISOString()).toBe("2026-11-20T01:59:00.000Z");
    expect(w.start.toISOString()).toBe("2026-11-20T01:29:00.000Z");
    expect(w.end.toISOString()).toBe("2026-11-20T02:09:00.000Z"); // đang diễn ra: tới bây giờ
    expect(w.stale).toBe(false);
    expect(chatWindow(pending, at(300)).end.toISOString()).toBe("2026-11-20T03:29:00.000Z"); // tối đa alert + 90'
    const done = { ...clone(pending), status: "resolved" as const, resolved_at: "2026-11-20T02:20:00Z" };
    const wd = chatWindow(done, at(600));
    expect(wd.end.toISOString()).toBe("2026-11-20T02:25:00.000Z"); // 5' sau resolved
    expect(wd.stale).toBe(true);
  });

  it("incident còn mới: chip vẫn hỏi theo bây giờ", () => {
    const u = clone(pending);
    u.rca!.confidence = "uncertain";
    const chips = incidentChips(u, at(10));
    expect(chips.map((c) => c.label)).toContain("Có K8s event bất thường nào trong 30 phút qua?");
    expect(chips.every((c) => c.label === c.question)).toBe(true);
  });

  it("incident đã cũ: chữ chip theo cửa sổ incident, câu gửi có mốc ISO UTC", () => {
    const u = clone(pending);
    u.rca!.confidence = "uncertain";
    const now = at(180);
    const labels = chatChips(u, now);
    const k8s = labels.find((l) => l.startsWith("K8s event bất thường quanh lúc alert ("));
    expect(k8s).toMatch(/^K8s event bất thường quanh lúc alert \(\d{2}:\d{2}–\d{2}:\d{2}\)$/);
    expect(labels.some((l) => l.includes("30 phút qua"))).toBe(false);
    const q = chipQuestion(u, k8s!, now);
    expect(q).toContain("từ 2026-11-20T01:29:00Z đến 2026-11-20T03:29:00Z (UTC");
    expect(q).toContain("alert sớm nhất 2026-11-20T01:59:00Z");
    // log lỗi của root cause cũng neo cửa sổ
    const logs = chatChips(pending, now).find((l) => l.startsWith("Log lỗi của paymentservice quanh lúc alert"));
    expect(chipQuestion(pending, logs!, now)).toContain("2026-11-20T01:29:00Z");
    // câu tự gõ / chip không theo cửa sổ: giữ nguyên
    expect(chipQuestion(u, "Còn gì nữa?", now)).toBe("Còn gì nữa?");
    expect(chipQuestion(u, TRACE_CHIP, now)).toBe(TRACE_CHIP);
  });

  it("chip dựng lúc render vẫn khớp khi bấm muộn hơn vài phút", () => {
    const label = chatChips({ ...clone(pending), rca: null }, at(40))[1];
    expect(chipQuestion({ ...clone(pending), rca: null }, label, at(45))).toContain("đến 2026-11-20T02:44:00Z");
  });

  it("incident đã resolved có chip golden signals quanh lúc alert", () => {
    const done = { ...clone(pending), status: "resolved" as const, resolved_at: "2026-11-20T02:20:00Z" };
    const labels = chatChips(done, at(600));
    expect(labels).toHaveLength(3);
    expect(labels[2]).toMatch(/^Golden signals của các service có alert quanh lúc alert \(/);
  });

  it("một phiên cho mỗi (tài khoản, incident)", () => {
    expect(incidentChatKey("sre1", "inc-a")).not.toBe(incidentChatKey("sre2", "inc-a"));
    expect(incidentChatKey("sre1", "inc-a")).not.toBe(incidentChatKey("sre1", "inc-b"));
  });
});

describe("làm gì bây giờ", () => {
  it("theo đề xuất chính, no_action, uncertain", () => {
    expect(nextStep(pending)).toMatchObject({ kind: "decide", title: "Chờ Team Lead duyệt: rollout_restart paymentservice" });
    const draft = clone(pending);
    draft.proposals[0].status = "draft";
    draft.commander = null;
    expect(nextStep(draft)).toMatchObject({ kind: "submit", detail: expect.stringContaining("nhận IC") });
    const na = clone(pending);
    na.proposals = [];
    na.rca!.no_action = { reason: "external_dependency", explanation: "Lỗi ở DNS ngoài cluster", suggested_steps: [], handoff: "team network", source: "agent" };
    expect(nextStep(na)).toMatchObject({ kind: "no_action", title: expect.stringContaining("team network") });
    const u = clone(pending);
    u.proposals = [];
    u.rca!.confidence = "uncertain";
    expect(nextStep(u).kind).toBe("investigate");
    expect(nextStep({ ...clone(pending), status: "resolved", proposals: [] }).kind).toBe("done");
  });
});
