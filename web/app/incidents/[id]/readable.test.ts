// Hiển thị số / nhãn (G6-17 phần 8): chỉ đổi cách hiện, không đổi dữ liệu.
import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";
import type { Evidence, ImpactSeries, Suspect } from "@/lib/types";

import { alertTiming, approxRatio, evidenceKindLabel, impactView, incidentWindowStart, suspectScores, tidyNumber, tidyNumbers } from "./readable";

describe("tidyNumbers", () => {
  it("rounds long floats inside free text", () => {
    expect(tidyNumbers("recommendationservice restarted 1.0526315789473684 times in 5m")).toBe(
      "recommendationservice restarted 1.05 times in 5m",
    );
    expect(tidyNumbers("ratio 0.043656 vs 2.000")).toBe("ratio 0.0437 vs 2");
    expect(tidyNumbers("z=-12.34567")).toBe("z=-12.35");
  });

  it("leaves IPs, clock times, versions and short numbers alone", () => {
    const s = 'dial tcp 10.43.123.184:8080 lúc 15:18:10.039 v0.10.7 p99 23.65s > 800ms ×3.2 1.5';
    expect(tidyNumbers(s)).toBe(s);
  });

  it("tidyNumber keeps 3 significant digits below 1", () => {
    expect(tidyNumber(0.001234)).toBe("0.00123");
    expect(tidyNumber(6802)).toBe("6802");
    expect(tidyNumber(14.910448)).toBe("14.91");
  });
});

describe("approxRatio", () => {
  it("reads like a human: 2 significant digits ≥ 100, integer ≥ 10, 1 decimal below", () => {
    expect(approxRatio(453.47)).toBe("450");
    expect(approxRatio(79.89)).toBe("80");
    expect(approxRatio(3.24)).toBe("3.2");
  });
});

describe("evidenceKindLabel", () => {
  const ev = (source: Evidence["source"], tool: string): Evidence => ({
    id: "x-1",
    source,
    service: null,
    text: "",
    observed_at: null,
    ref: { tool },
  });
  it("labels by ref.tool, falls back to the source label", () => {
    expect(evidenceKindLabel(ev("metrics", "alert"))).toBe("Alert");
    expect(evidenceKindLabel(ev("logs", "k8s.pods"))).toBe("Trạng thái pod");
    expect(evidenceKindLabel(ev("metrics", "fault_hint"))).toBe("Gợi ý thống kê (suy luận)");
    expect(evidenceKindLabel(ev("metrics", "rank_suspects"))).toBe("Xếp hạng thống kê");
    expect(evidenceKindLabel(ev("logs", "k8s.logs"))).toBe("Log");
    expect(evidenceKindLabel(ev("metrics", "metrics.golden"))).toBe("Metrics");
  });
});

describe("suspectScores", () => {
  it("real BARO scores: method name + relative reading, raw score in the tooltip", () => {
    const top5 = mocks.incidentById["inc-016e3985a6"].rca!.top5;
    const r = suspectScores(top5);
    expect(r.get("recommendationservice")).toMatchObject({ method: "BARO", relative: "gấp ~450× #2" });
    expect(r.get("recommendationservice")!.raw).toContain("BARO: 6802");
    expect(r.get("adservice")!.relative).toBe("~1/450 điểm #1");
  });

  it("close scores read as a percentage of #1; single suspect", () => {
    const s = (service: string, rank: number, score: number): Suspect => ({
      service,
      rank,
      score,
      first_anomaly_at: null,
      per_method: { baro: score },
    });
    const r = suspectScores([s("a", 1, 10), s("b", 2, 8)]);
    expect(r.get("a")!.relative).toBe("gấp ~1.3× #2");
    expect(r.get("b")!.relative).toBe("~80% điểm #1");
    expect(suspectScores([s("a", 1, 10)]).get("a")!.relative).toBe("nghi phạm duy nhất");
  });
});

describe("impactView", () => {
  const ctx = mocks.contextById["inc-016e3985a6"];
  const series = (signal: ImpactSeries["signal"]): ImpactSeries => {
    const s = ctx?.impact.find((x) => x.signal === signal);
    if (!s) throw new Error("thiếu mock context inc-016e3985a6");
    return s;
  };

  it("resolved latency incident: peak during the incident → last point back to baseline", () => {
    const v = impactView(series("latency_p99_seconds"), ctx!.alert_time, true);
    expect(v.peak).toBe(24.05);
    expect(v.peakAt).toMatch(/^2026-12-06T15:1/);
    expect(v.last).toBe(0.0458);
    expect(v.back).toBe(true);
    expect(v.showPeakNow).toBe(true);
    expect(v.tone).toBe("recovered");
    expect(v.ratioLabel).toBe("TB sau alert gấp ~82× nền");
  });

  it("still deviating → critical, no peak → now headline while open", () => {
    const s: ImpactSeries = {
      service: "frontend",
      signal: "latency_p99_seconds",
      points: [
        ["2026-12-06T15:00:00Z", 0.04],
        ["2026-12-06T15:20:00Z", 3],
        ["2026-12-06T15:25:00Z", 2],
      ],
      baseline: 0.04,
      current: 2,
      ratio: 60,
      level: 2,
      query: null,
    };
    const v = impactView(s, "2026-12-06T15:10:00Z", false);
    expect(v).toMatchObject({ peak: 3, back: false, showPeakNow: false, tone: "critical" });
  });

  it("a drop (request rate) uses the trough and reads as a share of baseline", () => {
    const s: ImpactSeries = {
      service: "frontend",
      signal: "request_rate",
      points: [
        ["2026-12-06T15:00:00Z", 10],
        ["2026-12-06T15:20:00Z", 2],
        ["2026-12-06T15:25:00Z", 9],
      ],
      baseline: 10,
      current: 9,
      ratio: 0.4,
      level: 2,
      query: null,
    };
    const v = impactView(s, "2026-12-06T15:10:00Z", true);
    expect(v).toMatchObject({ direction: "down", peak: 2, back: true, ratioLabel: "TB sau alert chỉ ~40% nền" });
  });
});

describe("incidentWindowStart", () => {
  it("context window first, else opened_at − 30', else null", () => {
    expect(incidentWindowStart({ opened_at: "2026-12-06T15:18:10Z" }, { window_start: "2026-12-06T14:48:10.039Z" })).toBe(
      "2026-12-06T14:48:10.039Z",
    );
    expect(incidentWindowStart({ opened_at: "2026-12-06T15:18:10Z" }, null)).toBe("2026-12-06T14:48:10.000Z");
    expect(incidentWindowStart({ opened_at: null }, null)).toBeNull();
  });
});

describe("alertTiming", () => {
  const a = {
    starts_at: "2026-12-06T15:18:10.039Z",
    ends_at: "2026-12-06T15:24:55.039Z",
    received_at: "2026-12-06T15:18:20.052Z",
    status: "resolved" as const,
  };
  it("webhook delay and firing duration", () => {
    expect(alertTiming(a, 0)).toEqual({ delay: "10 s", firing: "6 phút 45 s", ongoing: false });
  });
  it("still firing → up to now", () => {
    const now = Date.parse("2026-12-06T15:20:10.039Z");
    expect(alertTiming({ ...a, ends_at: null, status: "firing" }, now)).toEqual({ delay: "10 s", firing: "2 phút", ongoing: true });
  });
});

describe("markUtc / evidenceDisplayText (G6-17, G)", () => {
  it("gắn UTC cho giờ trần, không đụng ISO / giờ đã có UTC", async () => {
    const { markUtc, evidenceDisplayText } = await import("./readable");
    expect(markUtc("đỉnh 8 lúc 08:21:27 [bất thường]")).toBe("đỉnh 8 lúc 08:21:27 UTC [bất thường]");
    expect(markUtc("lúc 2026-12-06T15:00:00Z")).toBe("lúc 2026-12-06T15:00:00Z");
    expect(markUtc("lúc 15:00:00 UTC")).toBe("lúc 15:00:00 UTC");
    expect(markUtc("v0.10.7, 1:2:3")).toBe("v0.10.7, 1:2:3");
    expect(evidenceDisplayText("restarted 1.0526315789473684 times lúc 09:01:00")).toBe("restarted 1.05 times lúc 09:01:00 UTC");
  });
});
