// Deeplink Prometheus / Grafana cho evidence Metrics: chỉ dùng dữ liệu thật, thiếu thì mở trang công cụ + lý do.
import { describe, expect, it } from "vitest";

import {
  evidenceQuery,
  GRAFANA_URL,
  grafanaLink,
  grafanaLogsLink,
  JAEGER_URL,
  jaegerLink,
  promEndInput,
  PROMETHEUS_URL,
  prometheusLink,
} from "@/lib/monitoring-links";
import type { Evidence } from "@/lib/types";

const base: Evidence = {
  id: "m-1",
  source: "metrics",
  service: "paymentservice",
  text: "memory tăng",
  observed_at: "2026-11-20T01:57:00Z",
  ref: { tool: "prometheus.query", query: 'container_memory_working_set_bytes{pod=~"paymentservice.*"}' },
};

describe("prometheusLink", () => {
  it("deeplinks the evidence's own PromQL with a 1h window ending 30 min after the observation (UTC)", () => {
    const l = prometheusLink(base);
    expect(l.deep).toBe(true);
    expect(l.notice).toBeNull();
    const u = new URL(l.url);
    expect(`${u.origin}${u.pathname}`).toBe(`${PROMETHEUS_URL}/query`);
    expect(u.searchParams.get("g0.expr")).toBe('container_memory_working_set_bytes{pod=~"paymentservice.*"}');
    expect(u.searchParams.get("g0.tab")).toBe("graph");
    expect(u.searchParams.get("g0.range_input")).toBe("1h");
    expect(u.searchParams.get("g0.end_input")).toBe("2026-11-20 02:27:00");
  });

  it("never invents a query: real backend metric evidence (no ref.query) opens the query page with a notice", () => {
    const l = prometheusLink({ ...base, ref: { tool: "metrics.golden", signal: "latency", split_at: "2026-11-20T01:50:00Z" } });
    expect(l.deep).toBe(false);
    expect(l.url).toBe(`${PROMETHEUS_URL}/query`);
    expect(l.notice).toContain("tool=metrics.golden");
  });

  it("keeps the query but uses the default range when there is no timestamp", () => {
    const l = prometheusLink({ ...base, observed_at: null });
    const u = new URL(l.url);
    expect(l.deep).toBe(true);
    expect(u.searchParams.has("g0.end_input")).toBe(false);
    expect(l.notice).not.toBeNull();
  });
});

describe("grafanaLink", () => {
  it("opens the real service dashboard with service and ±30 min (epoch ms)", () => {
    const l = grafanaLink(base);
    const u = new URL(l.url);
    expect(l.deep).toBe(true);
    expect(u.pathname).toBe("/d/aiops-service-detail");
    expect(u.searchParams.get("var-service")).toBe("paymentservice");
    const t = Date.parse("2026-11-20T01:57:00Z");
    expect(u.searchParams.get("from")).toBe(String(t - 30 * 60 * 1000));
    expect(u.searchParams.get("to")).toBe(String(t + 30 * 60 * 1000));
  });

  it("without a service, opens Grafana home with a notice", () => {
    const l = grafanaLink({ ...base, service: null });
    expect(l.deep).toBe(false);
    expect(l.url).toBe(GRAFANA_URL);
    expect(l.notice).not.toBeNull();
  });
});

describe("jaegerLink / evidenceQuery (traces)", () => {
  const trace: Evidence = { ...base, id: "t-1", source: "traces", service: "checkoutservice", ref: {} };

  it("real backend: slowest_trace_id → /trace/<id>, and it is the copyable query", () => {
    const ev = { ...trace, ref: { tool: "jaeger.traces", slowest_trace_id: "abc123", error_trace_ids: ["e1"] } };
    expect(jaegerLink(ev)).toMatchObject({ url: `${JAEGER_URL}/trace/abc123`, deep: true, notice: null });
    expect(evidenceQuery(ev)).toEqual({ label: "Trace ID", value: "abc123", key: "slowest_trace_id" });
  });

  it("no trace id (mock jaeger.search): search by service + operation within ±30 min in microseconds", () => {
    const ev = { ...trace, ref: { tool: "jaeger.search", service: "checkoutservice", operation: "PaymentService/Charge" } };
    const u = new URL(jaegerLink(ev).url);
    const t = Date.parse("2026-11-20T01:57:00Z");
    expect(u.pathname).toBe("/search");
    expect(u.searchParams.get("service")).toBe("checkoutservice");
    expect(u.searchParams.get("operation")).toBe("PaymentService/Charge");
    expect(u.searchParams.get("start")).toBe(String((t - 30 * 60 * 1000) * 1000));
    expect(u.searchParams.get("end")).toBe(String((t + 30 * 60 * 1000) * 1000));
    expect(u.searchParams.get("lookback")).toBe("custom");
    expect(evidenceQuery(ev)).toBeNull();
  });
});

describe("evidenceQuery (metrics / logs)", () => {
  it("metrics: PromQL from ref.query", () => {
    expect(evidenceQuery(base)?.label).toBe("PromQL");
  });
  it("logs without a query → null (never invented)", () => {
    expect(evidenceQuery({ ...base, source: "logs", ref: { tool: "k8s.logs", pods: ["p-1"] } })).toBeNull();
  });
});

describe("grafanaLogsLink (logs)", () => {
  it("opens Grafana Explore with a filter hint, never an invented LogQL / datasource", () => {
    const l = grafanaLogsLink({ ...base, source: "logs", ref: { tool: "k8s.logs", pods: ["payment-1", "payment-2"] } });
    expect(l.url).toBe(`${GRAFANA_URL}/explore`);
    expect(l.deep).toBe(false);
    expect(l.notice).toContain("pod payment-1, payment-2");
  });
  it("falls back to the service when there is no pod", () => {
    expect(grafanaLogsLink({ ...base, source: "logs", ref: { tool: "k8s.logs" } }).notice).toContain("service paymentservice");
  });
});

describe("promEndInput", () => {
  it("formats UTC as Prometheus UI expects", () => {
    expect(promEndInput(Date.parse("2026-01-02T03:04:05Z"))).toBe("2026-01-02 03:04:05");
  });
});
