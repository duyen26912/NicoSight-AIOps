import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { ChangeNote, RCAResult } from "@/lib/types";

import {
  agentRankFor,
  changesByService,
  changesWithoutEvidence,
  firstRun,
  knownEvidenceIds,
  partitionEvidenceText,
  resolveEvidenceRef,
  rootOutsideTop5,
  splitEvidenceText,
  uncertainLean,
} from "./evidence-refs";
import { citedEvidence } from "./overview";

/** RCA mẫu không có thay đổi: mỗi test tự thêm c-N, không phụ thuộc mock (mock này có c-1 / c-2 từ G6-17). */
const base = (): RCAResult => {
  const rca: RCAResult = JSON.parse(JSON.stringify(mocks.incidentById["inc-7f3a9c21d0"].rca));
  return { ...rca, evidence: rca.evidence.filter((e) => e.source !== "changes"), changes: [] };
};

const change = (id: string, service: string | null, relation: ChangeNote["relation"] = "not_involved"): ChangeNote => ({
  evidence_id: id,
  service,
  at: "2026-11-20T01:55:00Z",
  text: `rollout ${service}`,
  source: "k8s",
  relation,
  cited: false,
});

describe("resolveEvidenceRef", () => {
  it("id trong sổ → evidence; c-N chỉ có trong rca.changes → change; còn lại → missing", () => {
    const rca = { ...base(), changes: [change("c-1", "paymentservice")] };
    expect(resolveEvidenceRef("m-1", rca)).toMatchObject({ kind: "evidence", evidence: { id: "m-1" } });
    expect(resolveEvidenceRef("c-1", rca)).toMatchObject({ kind: "change", change: { evidence_id: "c-1" } });
    expect(resolveEvidenceRef("m-99", rca)).toEqual({ kind: "missing" });
    expect(resolveEvidenceRef("m-1", null)).toEqual({ kind: "missing" });
  });

  it("knownEvidenceIds gồm cả c-N, không trùng", () => {
    const rca = { ...base(), changes: [change("c-1", "x"), change("c-1", "x")] };
    expect(knownEvidenceIds(rca)).toEqual(["m-1", "l-1", "l-2", "t-1", "c-1"]);
    expect(knownEvidenceIds(null)).toEqual([]);
  });

  it("chat: citedEvidence nhận cả c-N", () => {
    expect(citedEvidence("deploy [c-2] rồi lỗi [m-1]", ["m-1", "c-2"])).toEqual(["c-2", "m-1"]);
  });
});

describe("splitEvidenceText", () => {
  it("tách [m-6] và [m-6, l-1]; giữ chữ và id runbook", () => {
    expect(splitEvidenceText("restart [m-6], lỗi [l-1, t-4]. Xem [rb-02]")).toEqual([
      { text: "restart " },
      { ids: ["m-6"] },
      { text: ", lỗi " },
      { ids: ["l-1", "t-4"] },
      { text: ". Xem [rb-02]" },
    ]);
  });

  it("chữ không có id → một phần", () => {
    expect(splitEvidenceText("không có id")).toEqual([{ text: "không có id" }]);
    expect(splitEvidenceText("[c-3]")).toEqual([{ ids: ["c-3"] }]);
  });
});

describe("partitionEvidenceText", () => {
  it("giữ id đã kiểm trong câu, đưa id chưa xác minh ra danh sách riêng", () => {
    const rca = { ...base(), changes: [change("c-1", "paymentservice")] };
    expect(partitionEvidenceText("bộ nhớ tăng [m-1, m-50] sau deploy [c-1], log lỗi [l-11, l-13].", rca)).toEqual({
      parts: [{ text: "bộ nhớ tăng " }, { ids: ["m-1"] }, { text: " sau deploy " }, { ids: ["c-1"] }, { text: ", log lỗi." }],
      unverified: ["m-50", "l-11", "l-13"],
    });
  });

  it("bỏ cả khoảng trắng trước nhóm id bị bỏ hết; không lặp id chưa xác minh", () => {
    expect(partitionEvidenceText("tăng [m-50] rồi giảm [m-50, m-52]. Xem [rb-02]", base())).toEqual({
      parts: [{ text: "tăng rồi giảm. Xem [rb-02]" }],
      unverified: ["m-50", "m-52"],
    });
  });

  it("không có rca → mọi id đều chưa xác minh; không có id → giữ nguyên", () => {
    expect(partitionEvidenceText("lỗi [m-1]", null)).toEqual({ parts: [{ text: "lỗi" }], unverified: ["m-1"] });
    expect(partitionEvidenceText("không có id", base())).toEqual({ parts: [{ text: "không có id" }], unverified: [] });
  });
});

describe("firstRun", () => {
  it("đọc runs[0] thật, bỏ trường sai kiểu", () => {
    const rca = base();
    rca.runs = [
      {
        root_cause: "recommendationservice",
        fault_type: "pod_failure",
        ranking: ["recommendationservice", 3, "frontend"],
        evidence_ids: ["m-6", "l-1"],
        ruled_out: [{ service: "adservice", reason: "ổn", evidence_ids: ["m-7"] }, { reason: "thiếu service" }],
        tokens: 34432,
        iterations: 3,
        cost_usd: 0.0028,
      },
    ];
    const run = firstRun(rca)!;
    expect(run.rootCause).toBe("recommendationservice");
    expect(run.faultType).toBe("pod_failure");
    expect(run.ranking).toEqual(["recommendationservice", "frontend"]);
    expect(run.ruledOut).toEqual([{ service: "adservice", reason: "ổn", evidence_ids: ["m-7"] }]);
    expect(run.tokens).toBe(34432);
    expect(run.iterations).toBe(3);
    expect(run.toolCalls).toBeNull();
  });

  it("không có runs / runs rác → null hoặc rỗng", () => {
    expect(firstRun({ runs: [] })).toBeNull();
    expect(firstRun({ runs: ["x"] })).toBeNull();
    expect(firstRun(null)).toBeNull();
    const run = firstRun({ runs: [{ fault_type: "bogus", tool_calls: [{}, {}] }] })!;
    expect(run.faultType).toBeNull();
    expect(run.toolCalls).toBe(2);
    expect(run.rootCause).toBeNull();
  });
});

describe("uncertainLean", () => {
  const uncertain = (reason: RCAResult["uncertain_reason"], run: Record<string, unknown> | null) => ({
    ...base(),
    confidence: "uncertain" as const,
    root_cause: null,
    uncertain_reason: reason,
    runs: run ? [run] : [],
  });

  it("Verifier bác: nêu service agent nghiêng về + lý do", () => {
    const lean = uncertainLean(uncertain("insufficient_sources", { root_cause: "currencyservice" }));
    expect(lean?.service).toBe("currencyservice");
    expect(lean?.sentence).toMatch(/^Agent nghiêng về currencyservice, Verifier không chấp nhận: Không đủ bằng chứng/);
  });

  it("không có root_cause thì lấy ranking[0]; lỗi chạy không đổ cho Verifier", () => {
    const lean = uncertainLean(uncertain("timeout", { ranking: ["frontend", "cartservice"] }));
    expect(lean?.service).toBe("frontend");
    expect(lean?.sentence).toContain("nhưng không kết luận");
    expect(lean?.sentence).not.toContain("Verifier");
  });

  it("kết luận đã nhận hoặc agent không nêu gì → null", () => {
    expect(uncertainLean(base())).toBeNull();
    expect(uncertainLean(uncertain("insufficient_sources", null))).toBeNull();
    expect(uncertainLean(uncertain("error", { ranking: [] }))).toBeNull();
  });
});

describe("Top-5: thứ tự agent, ngoài top-5, thay đổi", () => {
  it("agentRankFor: lên / xuống / không xếp", () => {
    const rca = { ranking: ["b", "a", "c"] };
    expect(agentRankFor(rca, "b", 2)).toEqual({ rank: 1, shift: 1 });
    expect(agentRankFor(rca, "a", 1)).toEqual({ rank: 2, shift: -1 });
    expect(agentRankFor(rca, "c", 3)).toEqual({ rank: 3, shift: 0 });
    expect(agentRankFor(rca, "z", 4)).toEqual({ rank: null, shift: null });
  });

  it("rootOutsideTop5", () => {
    const rca = base();
    expect(rootOutsideTop5(rca)).toBeNull();
    expect(rootOutsideTop5({ ...rca, root_cause: "redis-cart" })).toBe("redis-cart");
    expect(rootOutsideTop5({ ...rca, root_cause: null })).toBeNull();
    expect(rootOutsideTop5({ ...rca, root_cause: "x", top5: [] })).toBeNull();
  });

  it("changesByService gom theo service, bỏ thay đổi không gắn service", () => {
    const m = changesByService({ changes: [change("c-1", "a"), change("c-2", "a", "suspect"), change("c-3", null)] });
    expect([...m.keys()]).toEqual(["a"]);
    expect(m.get("a")!.map((c) => c.evidence_id)).toEqual(["c-1", "c-2"]);
    expect(changesByService({}).size).toBe(0);
  });

  it("changesWithoutEvidence: chỉ thay đổi chưa có evidence cùng id", () => {
    const rca = base();
    rca.evidence = [...rca.evidence, { id: "c-1", source: "changes", service: "a", text: "x", observed_at: null, ref: {} }];
    rca.changes = [change("c-1", "a"), change("c-2", "b")];
    expect(changesWithoutEvidence(rca).map((c) => c.evidence_id)).toEqual(["c-2"]);
  });
});
