// Deeplink Prometheus / Grafana cho evidence Metrics: chỉ dùng dữ liệu thật, thiếu thì mở trang công cụ + lý do.
import { describe, expect, it } from "vitest";

import {
  alertGrafanaLink,
  alertmanagerLink,
  alertMatcher,
  alertPrometheusLink,
  alertRuleLink,
  ruleExpr,
  errorTraceLinks,
  evidencePromQL,
  evidenceQuery,
  grafanaLink,
  impactGrafanaLink,
  impactPrometheusLink,
  jaegerLink,
  kubectlLogsCommand,
  kubectlPodCommands,
  type MonitoringUrls,
  promEndInput,
  prometheusLink,
  promRangeInput,
} from "@/lib/monitoring-links";
import type { Alert, Evidence, ImpactSeries } from "@/lib/types";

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

describe("jaegerLink deep flag (G6-17)", () => {
  const trace: Evidence = { ...base, id: "t-1", source: "traces", service: "frontend", ref: { tool: "service_graph" } };
  it("search page without trace id AND without time is not a deeplink", () => {
    const l = jaegerLink({ ...trace, observed_at: null }, URLS);
    expect(l.deep).toBe(false);
    expect(l.notice).toContain("không có thời điểm");
  });
  it("search page with time stays a deeplink", () => {
    expect(jaegerLink(trace, URLS).deep).toBe(true);
  });
});

describe("errorTraceLinks", () => {
  it("one /trace/<id> link per error_trace_ids item, deduped", () => {
    const ev: Evidence = { ...base, source: "traces", ref: { tool: "jaeger.traces", error_trace_ids: ["a1", "b2", "a1", 3, ""] } };
    expect(errorTraceLinks(ev, URLS)).toEqual([
      { id: "a1", url: "http://cum-a:30686/trace/a1" },
      { id: "b2", url: "http://cum-a:30686/trace/b2" },
    ]);
  });
  it("no ids → empty", () => {
    expect(errorTraceLinks(base, URLS)).toEqual([]);
  });
});

describe("kubectl for pod status and logs without a timestamp (G6-17)", () => {
  const pod: Evidence = { ...base, id: "l-1", source: "logs", ref: { tool: "k8s.pods", pod: "rec-5977-hphm2" } };
  it("k8s.pods → describe pod + events of that pod, not kubectl logs", () => {
    expect(kubectlPodCommands(pod, "boutique")).toBe(
      "kubectl describe pod rec-5977-hphm2 -n boutique\n" +
        "kubectl get events -n boutique --field-selector involvedObject.name=rec-5977-hphm2",
    );
  });
  it("no namespace or pod → null", () => {
    expect(kubectlPodCommands(pod, null)).toBeNull();
    expect(kubectlPodCommands({ ...pod, ref: { tool: "k8s.pods" } }, "boutique")).toBeNull();
  });
  it("logs with observed_at null use the incident window start instead of --since=1h", () => {
    const logs: Evidence = { ...base, source: "logs", observed_at: null, ref: { tool: "k8s.logs", pods: ["frontend-1"] } };
    expect(kubectlLogsCommand(logs, "boutique", "2026-12-06T14:48:10.039Z")).toBe(
      "kubectl logs -n boutique frontend-1 --all-containers --timestamps --since-time=2026-12-06T14:48:10Z",
    );
    // observed_at thắng window
    expect(kubectlLogsCommand({ ...logs, observed_at: "2026-11-20T01:57:00Z" }, "boutique", "2026-12-06T14:48:10Z")).toContain(
      "--since-time=2026-11-20T01:27:00Z",
    );
  });
});

describe("impact series links (G6-17)", () => {
  const series: ImpactSeries = {
    service: "frontend",
    signal: "latency_p99_seconds",
    points: [],
    baseline: 0.044,
    current: 0.046,
    ratio: 81.56,
    level: 2,
    query: 'aiops:service_latency_p99_seconds:2m{service="frontend"}',
  };
  const range = { start: "2026-12-06T14:48:10.039Z", end: "2026-12-06T15:29:55.039Z" };
  it("Prometheus: the backend's own query over the context window", () => {
    const l = impactPrometheusLink(series, range, URLS);
    const u = new URL(l.url);
    expect(l.deep).toBe(true);
    expect(u.searchParams.get("g0.expr")).toBe(series.query);
    expect(u.searchParams.get("g0.range_input")).toBe("42m");
    expect(u.searchParams.get("g0.end_input")).toBe("2026-12-06 15:29:55");
  });
  it("Prometheus without query → query page + notice (never invented)", () => {
    const l = impactPrometheusLink({ ...series, query: null }, range, URLS);
    expect(l).toMatchObject({ url: "http://cum-a:30090/query", deep: false });
    expect(l.notice).toContain("latency_p99_seconds");
  });
  it("Grafana: service dashboard with from/to = window", () => {
    const u = new URL(impactGrafanaLink(series, range, URLS).url);
    expect(u.searchParams.get("var-service")).toBe("frontend");
    expect(u.searchParams.get("from")).toBe(String(Date.parse(range.start)));
    expect(u.searchParams.get("to")).toBe(String(Date.parse(range.end)));
  });
  it("missing window → default range with a notice", () => {
    const l = impactPrometheusLink(series, { start: null, end: null }, URLS);
    expect(new URL(l.url).searchParams.has("g0.range_input")).toBe(false);
    expect(l.notice).not.toBeNull();
  });
  it("promRangeInput rounds up to whole minutes", () => {
    expect(promRangeInput(60_000)).toBe("1m");
    expect(promRangeInput(61_000)).toBe("2m");
    expect(promRangeInput(0)).toBe("1m");
  });
});

describe("alert links (G6-17)", () => {
  const alert: Alert = {
    id: "a1",
    source: "alertmanager",
    dedup_key: "f1",
    status: "resolved",
    acknowledged: false,
    service: "recommendationservice",
    name: "PodRestarting",
    severity: "warning",
    signal: "availability",
    summary: "x",
    starts_at: "2026-12-06T15:18:10Z",
    ends_at: "2026-12-06T15:24:55Z",
    received_at: "2026-12-06T15:18:20Z",
    labels: { alertname: "PodRestarting", service: "recommendationservice" },
    generator_url: null,
    incident_id: "inc-1",
  };
  it("matcher from real labels, quotes escaped", () => {
    expect(alertMatcher(alert)).toBe('{alertname="PodRestarting",service="recommendationservice"}');
    expect(alertMatcher({ ...alert, service: null, labels: { alertname: 'a"b\\c' } })).toBe('{alertname="a\\"b\\\\c"}');
  });
  it("Alertmanager only while firing, filter encoded", () => {
    expect(alertmanagerLink(alert, URLS)).toBeNull();
    const l = alertmanagerLink({ ...alert, status: "firing" }, URLS)!;
    expect(l.url).toBe(
      "http://cum-a:30093/#/alerts?filter=" + encodeURIComponent('{alertname="PodRestarting",service="recommendationservice"}'),
    );
    expect(alertmanagerLink({ ...alert, status: "firing", source: "pagerduty" }, URLS)).toBeNull();
  });
  it("Prometheus ALERTS over starts_at − 30' → ends_at + 30'", () => {
    const u = new URL(alertPrometheusLink(alert, URLS, Date.parse("2026-12-07T00:00:00Z")).url);
    expect(u.searchParams.get("g0.expr")).toBe('ALERTS{alertname="PodRestarting",service="recommendationservice"}');
    expect(u.searchParams.get("g0.end_input")).toBe("2026-12-06 15:54:55");
    expect(u.searchParams.get("g0.range_input")).toBe("67m");
  });
  it("still firing → end = now + 30'", () => {
    const now = Date.parse("2026-12-06T15:20:10Z");
    const u = new URL(alertPrometheusLink({ ...alert, ends_at: null }, URLS, now).url);
    expect(u.searchParams.get("g0.end_input")).toBe("2026-12-06 15:50:10");
    const g = new URL(alertGrafanaLink({ ...alert, ends_at: null }, URLS, now).url);
    expect(g.searchParams.get("to")).toBe(String(now + 30 * 60 * 1000));
  });
});

describe("ruleExpr / alertRuleLink (G6-17)", () => {
  const urls = { prometheus: "https://prom.example", grafana: "https://graf.example", jaeger: "https://jaeger.example", alertmanager: "https://am.example" } as unknown as MonitoringUrls;
  const gen = "http://kps-prometheus.monitoring:9090/graph?g0.expr=histogram_quantile%280.99%2C+x%29+%3E+0.5&g0.tab=1";
  it("lấy g0.expr, bỏ host nội bộ", () => {
    expect(ruleExpr(gen)).toBe("histogram_quantile(0.99, x) > 0.5");
    expect(ruleExpr(null)).toBeNull();
    expect(ruleExpr("không phải url")).toBeNull();
  });
  it("link về Prometheus công khai với biểu thức của rule; không có generatorURL thì null", () => {
    const l = alertRuleLink({ generator_url: gen, starts_at: "2026-12-06T15:18:00Z", ends_at: null }, urls, Date.parse("2026-12-06T15:30:00Z"));
    expect(l?.url.startsWith("https://prom.example")).toBe(true);
    expect(new URL(l!.url).searchParams.get("g0.expr")).toBe("histogram_quantile(0.99, x) > 0.5");
    expect(l!.url).not.toContain("kps-prometheus");
    expect(alertRuleLink({ generator_url: null, starts_at: "2026-12-06T15:18:00Z", ends_at: null }, urls, 0)).toBeNull();
  });
});
