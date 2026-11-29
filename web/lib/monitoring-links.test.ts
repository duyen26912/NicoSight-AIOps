// Deeplink Prometheus / Grafana cho evidence Metrics: chỉ dùng dữ liệu thật, thiếu thì mở trang công cụ + lý do.
import { describe, expect, it } from "vitest";

import {
  evidencePromQL,
  evidenceQuery,
  grafanaLink,
  jaegerLink,
  kubectlLogsCommand,
  type MonitoringUrls,
  promEndInput,
  prometheusLink,
} from "@/lib/monitoring-links";
import type { Evidence } from "@/lib/types";

// URL lúc chạy (G4-23): truyền vào, không còn hằng số nướng lúc build.
const URLS: MonitoringUrls = {
  prometheus: "http://cum-a:30090",
  grafana: "https://grafana.cum-a.vn",
  jaeger: "http://cum-a:30686",
  alertmanager: "http://cum-a:30093",
};
const PROMETHEUS_URL = URLS.prometheus;
const GRAFANA_URL = URLS.grafana;
const JAEGER_URL = URLS.jaeger;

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
    const l = prometheusLink(base, URLS);
    expect(l.deep).toBe(true);
    expect(l.notice).toBeNull();
    const u = new URL(l.url);
    expect(`${u.origin}${u.pathname}`).toBe(`${PROMETHEUS_URL}/query`);
    expect(u.searchParams.get("g0.expr")).toBe('container_memory_working_set_bytes{pod=~"paymentservice.*"}');
    expect(u.searchParams.get("g0.tab")).toBe("graph");
    expect(u.searchParams.get("g0.range_input")).toBe("1h");
    expect(u.searchParams.get("g0.end_input")).toBe("2026-11-20 02:27:00");
  });

  it("never invents a query: metric evidence without ref.query (replay) opens the query page with a notice", () => {
    const l = prometheusLink({ ...base, ref: { tool: "metrics.golden", signal: "latency", split_at: "2026-11-20T01:50:00Z" } }, URLS);
    expect(l.deep).toBe(false);
    expect(l.url).toBe(`${PROMETHEUS_URL}/query`);
    expect(l.notice).toContain("tool=metrics.golden");
  });

  it("keeps the query but uses the default range when there is no timestamp", () => {
    const l = prometheusLink({ ...base, observed_at: null }, URLS);
    const u = new URL(l.url);
    expect(l.deep).toBe(true);
    expect(u.searchParams.has("g0.end_input")).toBe(false);
    expect(l.notice).not.toBeNull();
  });
});

describe("grafanaLink", () => {
  it("opens the real service dashboard with service and ±30 min (epoch ms)", () => {
    const l = grafanaLink(base, URLS);
    const u = new URL(l.url);
    expect(l.deep).toBe(true);
    expect(u.pathname).toBe("/d/aiops-service-detail");
    expect(u.searchParams.get("var-service")).toBe("paymentservice");
    const t = Date.parse("2026-11-20T01:57:00Z");
    expect(u.searchParams.get("from")).toBe(String(t - 30 * 60 * 1000));
    expect(u.searchParams.get("to")).toBe(String(t + 30 * 60 * 1000));
  });

  it("without a service, opens Grafana home with a notice", () => {
    const l = grafanaLink({ ...base, service: null }, URLS);
    expect(l.deep).toBe(false);
    expect(l.url).toBe(GRAFANA_URL);
    expect(l.notice).not.toBeNull();
  });
});

describe("jaegerLink / evidenceQuery (traces)", () => {
  const trace: Evidence = { ...base, id: "t-1", source: "traces", service: "checkoutservice", ref: {} };

  it("real backend: slowest_trace_id → /trace/<id>, and it is the copyable query", () => {
    const ev = { ...trace, ref: { tool: "jaeger.traces", slowest_trace_id: "abc123", error_trace_ids: ["e1"] } };
    expect(jaegerLink(ev, URLS)).toMatchObject({ url: `${JAEGER_URL}/trace/abc123`, deep: true, notice: null });
    expect(evidenceQuery(ev)).toEqual({ label: "Trace ID", value: "abc123", key: "slowest_trace_id" });
  });

  it("no trace id (mock jaeger.search): search by service + operation within ±30 min in microseconds", () => {
    const ev = { ...trace, ref: { tool: "jaeger.search", service: "checkoutservice", operation: "PaymentService/Charge" } };
    const u = new URL(jaegerLink(ev, URLS).url);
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

describe("promEndInput", () => {
  it("formats UTC as Prometheus UI expects", () => {
    expect(promEndInput(Date.parse("2026-01-02T03:04:05Z"))).toBe("2026-01-02 03:04:05");
  });
});

describe("real backend PromQL (G4-23): metrics and service-graph edges carry ref.query", () => {
  const golden: Evidence = {
    ...base,
    ref: { tool: "metrics.golden", signal: "latency_p99_seconds", split_at: "2026-11-20T01:50:00Z", query: 'aiops:service_latency_p99_seconds:2m{service="paymentservice"}' },
  };
  it("opens Prometheus with the exact query the backend ran", () => {
    const u = new URL(prometheusLink(golden, URLS).url);
    expect(u.origin).toBe("http://cum-a:30090");
    expect(u.searchParams.get("g0.expr")).toBe('aiops:service_latency_p99_seconds:2m{service="paymentservice"}');
  });

  const edge: Evidence = {
    id: "t-3",
    source: "traces",
    service: "cartservice",
    text: "Lời gọi checkoutservice → cartservice tỉ lệ lỗi tăng",
    observed_at: "2026-11-20T01:57:00Z",
    ref: { tool: "service_graph.edge_errors", client: "checkoutservice", server: "cartservice", query: "FAIL / REQ" },
  };
  it("edge evidence: PromQL is copyable and opens Prometheus", () => {
    expect(evidencePromQL(edge)).toBe("FAIL / REQ");
    expect(evidenceQuery(edge)).toEqual({ label: "PromQL", value: "FAIL / REQ", key: "query" });
    expect(prometheusLink(edge, URLS).deep).toBe(true);
  });
  it("edge evidence: Jaeger searches the CALLER (callee often has no tracing), never the callee", () => {
    const l = jaegerLink(edge, URLS);
    const u = new URL(l.url);
    expect(u.pathname).toBe("/search");
    expect(u.searchParams.get("service")).toBe("checkoutservice");
    expect(l.passed).toContain("service gọi (caller)");
    expect(l.notice).toContain("cartservice");
  });
  it("a non-PromQL query on logs is not treated as PromQL", () => {
    expect(evidencePromQL({ ...base, source: "logs", ref: { tool: "k8s.logs", query: "x" } })).toBeNull();
  });
});

describe("kubectlLogsCommand (logs: no Loki, logs come from the Kubernetes API)", () => {
  const logs: Evidence = { ...base, id: "l-1", source: "logs", ref: { tool: "k8s.logs", pods: ["payment-1", "payment-2"] } };
  it("one command per pod, from 30 min before the observation", () => {
    expect(kubectlLogsCommand(logs, "boutique")).toBe(
      "kubectl logs -n boutique payment-1 --all-containers --timestamps --since-time=2026-11-20T01:27:00Z\n" +
        "kubectl logs -n boutique payment-2 --all-containers --timestamps --since-time=2026-11-20T01:27:00Z",
    );
  });
  it("falls back to the service Deployment, and to --since=1h without a timestamp", () => {
    expect(kubectlLogsCommand({ ...logs, observed_at: null, ref: { tool: "k8s.logs" } }, "shop")).toBe(
      "kubectl logs -n shop deploy/paymentservice --all-containers --timestamps --since=1h",
    );
  });
  it("returns null without namespace or target (never guesses)", () => {
    expect(kubectlLogsCommand(logs, null)).toBeNull();
    expect(kubectlLogsCommand({ ...logs, service: null, ref: { tool: "k8s.logs" } }, "boutique")).toBeNull();
  });
});
