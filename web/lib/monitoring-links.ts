// Deeplink sang công cụ giám sát của cụm cho drawer Evidence.
// Nguyên tắc: chỉ dùng dữ liệu evidence THẬT. Không tự viết PromQL, không đoán panel. Thiếu dữ liệu → mở trang
// của công cụ và trả kèm lý do để UI báo rõ.
//
// URL công cụ là cấu hình LÚC CHẠY (G4-23, lib/monitoring-settings.ts): Team Lead sửa trên trang Cài đặt, lưu DB của
// từng cụm; mặc định http://<hostname đang mở dashboard>:<NodePort>. Trước đây là NEXT_PUBLIC_* nướng lúc build với IP
// của cụm testing, nên image production mở công cụ của cụm testing.
//
// Đã kiểm tra với hệ thống đang chạy (23/11/2026):
// - Prometheus 3.15.1: trang /query đọc g0.expr · g0.tab (graph|table) · g0.range_input (vd. "1h") ·
//   g0.end_input (UTC "YYYY-MM-DD HH:mm:ss") — đúng tên tham số trong bundle UI của chính server.
// - Grafana 13.2.4: dashboard "Online Boutique · Service" uid `aiops-service-detail`, biến `service`
//   (infra/dashboards/aiops-service-detail.json); from/to nhận epoch ms. Xem không cần đăng nhập sau G4-24
//   (anonymous Viewer); trước đó Grafana giữ đường dẫn đích qua `redirectTo` sau khi đăng nhập.
// - Jaeger UI: /trace/:id và /search?service&operation&start&end (micro-giây)&lookback=custom&limit.
// - Alertmanager UI cổ điển: /#/alerts?filter={matcher} (G6-17: chưa kiểm trên bản đang chạy; chỉ còn alert đang firing).
// Jaeger chạy in-memory: trace cũ mất khi Jaeger restart / hết bộ nhớ, nên link trace kèm lời nhắc (JAEGER_IN_MEMORY).
import type { Alert, Evidence, ImpactSeries } from "@/lib/types";

/** URL gốc (không "/" cuối) của từng công cụ giám sát, đã giải từ cấu hình lúc chạy. */
export interface MonitoringUrls {
  prometheus: string;
  grafana: string;
  jaeger: string;
  alertmanager: string;
}

/** Dashboard theo service có sẵn trong repo (infra/dashboards/aiops-service-detail.json). */
export const GRAFANA_SERVICE_DASHBOARD_UID = "aiops-service-detail";

/** Khung thời gian quanh thời điểm evidence: 30 phút trước → 30 phút sau. */
export const WINDOW_BEFORE_MS = 30 * 60 * 1000;
export const WINDOW_AFTER_MS = 30 * 60 * 1000;
const RANGE_INPUT = "1h"; // = WINDOW_BEFORE_MS + WINDOW_AFTER_MS

export interface ToolLink {
  url: string;
  /** true = mở đúng dữ liệu của evidence; false = chỉ mở trang công cụ. */
  deep: boolean;
  /** Dữ liệu đã truyền theo link (để UI liệt kê). */
  passed: string[];
  /** Thiếu gì nên không deeplink đầy đủ được (null = không thiếu). */
  notice: string | null;
}

function observedMs(ev: Evidence): number | null {
  if (!ev.observed_at) return null;
  const t = Date.parse(ev.observed_at);
  return Number.isNaN(t) ? null : t;
}

const pad = (n: number) => n.toString().padStart(2, "0");

/** Định dạng Prometheus UI ghi vào g0.end_input: UTC "YYYY-MM-DD HH:mm:ss". */
export function promEndInput(ms: number): string {
  const d = new Date(ms);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
}

const str = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);

/** Evidence cạnh gọi client → server từ service graph của Prometheus (G3-05 / G3-07). */
export function isEdgeEvidence(ev: Evidence): boolean {
  return (str(ev.ref.tool) ?? "").startsWith("service_graph") && str(ev.ref.client) !== null;
}

/** PromQL do tool đã chạy, chỉ khi evidence thật sự mang theo (`ref.query`, backend ghi từ G4-23). */
export function evidencePromQL(ev: Evidence): string | null {
  if (ev.source !== "metrics" && !isEdgeEvidence(ev)) return null; // `query` của nguồn khác không phải PromQL
  return str(ev.ref.query);
}

export function prometheusLink(ev: Evidence, urls: MonitoringUrls): ToolLink {
  const expr = evidencePromQL(ev);
  if (!expr) {
    const tool = str(ev.ref.tool) ?? "không rõ";
    return {
      url: `${urls.prometheus}/query`,
      deep: false,
      passed: [],
      notice: `Bằng chứng không kèm câu PromQL (tool=${tool}), nên chỉ mở trang truy vấn của Prometheus.`,
    };
  }
  const params = new URLSearchParams({ "g0.expr": expr, "g0.tab": "graph" });
  const passed = ["PromQL"];
  const t = observedMs(ev);
  if (t !== null) {
    params.set("g0.range_input", RANGE_INPUT);
    params.set("g0.end_input", promEndInput(t + WINDOW_AFTER_MS));
    passed.push("khoảng thời gian");
  }
  return {
    url: `${urls.prometheus}/query?${params.toString()}`,
    deep: true,
    passed,
    notice: t === null ? "Bằng chứng không có thời điểm quan sát, Prometheus dùng khoảng thời gian mặc định." : null,
  };
}

/** Trace ID có thật trong evidence: `trace_id`, hoặc `slowest_trace_id` (tool jaeger.traces của backend). */
export function evidenceTraceId(ev: Evidence): string | null {
  return str(ev.ref.trace_id) ?? str(ev.ref.slowest_trace_id);
}

/**
 * "Query" gốc của evidence cho card Tham chiếu + nút Copy: PromQL / câu truy vấn log (`ref.query`) hoặc Trace ID.
 * Trả null khi evidence không mang câu truy vấn nào — không tự dựng.
 */
export function evidenceQuery(ev: Evidence): { label: string; value: string; key: string } | null {
  if (ev.source === "traces") {
    const id = evidenceTraceId(ev);
    if (id) return { label: "Trace ID", value: id, key: str(ev.ref.trace_id) ? "trace_id" : "slowest_trace_id" };
  }
  const q = str(ev.ref.query);
  if (!q) return null;
  const label = evidencePromQL(ev) ? "PromQL" : ev.source === "logs" ? "Truy vấn log" : "Truy vấn";
  return { label, value: q, key: "query" };
}

export function jaegerLink(ev: Evidence, urls: MonitoringUrls): ToolLink {
  const traceId = evidenceTraceId(ev);
  if (traceId) {
    return { url: `${urls.jaeger}/trace/${encodeURIComponent(traceId)}`, deep: true, passed: ["Trace ID"], notice: null };
  }
  // Cạnh gọi (service_graph.*): đo ở span CLIENT của caller, callee thường không phát trace (vd. service không gắn
  // tracing) → tìm theo callee ra trang trống. Tìm trace của caller trong khung giờ: request tới callee nằm trong đó.
  const edge = isEdgeEvidence(ev);
  const service = edge ? str(ev.ref.client) : (str(ev.ref.service) ?? ev.service);
  if (!service) {
    return { url: urls.jaeger, deep: false, passed: [], notice: "Bằng chứng không có Trace ID hay service, nên chỉ mở trang chủ Jaeger." };
  }
  const params = new URLSearchParams({ service, limit: "20" });
  const passed = [edge ? "service gọi (caller)" : "service"];
  const operation = str(ev.ref.operation);
  if (operation) {
    params.set("operation", operation);
    passed.push("operation");
  }
  const t = observedMs(ev);
  if (t !== null) {
    params.set("start", String((t - WINDOW_BEFORE_MS) * 1000)); // Jaeger dùng micro-giây
    params.set("end", String((t + WINDOW_AFTER_MS) * 1000));
    params.set("lookback", "custom");
    passed.push("khoảng thời gian");
  }
  const callee = str(ev.ref.server) ?? ev.service;
  const noTime = t === null ? " Bằng chứng không có thời điểm quan sát nên Jaeger tìm theo khoảng mặc định (gần đây), có thể không phải lúc sự cố." : "";
  return {
    url: `${urls.jaeger}/search?${params.toString()}`,
    // G6-17: không Trace ID mà cũng không giờ thì trang tìm không trỏ đúng dữ liệu của bằng chứng → không coi là deeplink.
    deep: t !== null,
    passed,
    notice:
      (edge
        ? `Cạnh gọi không có Trace ID: mở trace của ${service} (service gọi), tìm span gọi tới ${callee ?? "service bị gọi"}.`
        : "Bằng chứng không kèm Trace ID, nên mở trang tìm trace theo service.") + noTime,
  };
}

/** Jaeger lưu trace trong bộ nhớ: incident cũ có thể mở ra trang trống. */
export const JAEGER_IN_MEMORY =
  "Jaeger chạy in-memory: trace của incident cũ có thể đã mất (Jaeger restart / hết bộ nhớ), khi đó trang trace trống.";

/** Mỗi id trong `ref.error_trace_ids` (tool jaeger.traces) một link /trace/<id>; không có thì rỗng. */
export function errorTraceLinks(ev: Evidence, urls: MonitoringUrls): { id: string; url: string }[] {
  const ids = Array.isArray(ev.ref.error_trace_ids) ? ev.ref.error_trace_ids : [];
  return [...new Set(ids.map(str).filter((x): x is string => x !== null))].map((id) => ({
    id,
    url: `${urls.jaeger}/trace/${encodeURIComponent(id)}`,
  }));
}

const isoSecond = (t: number) => new Date(t).toISOString().replace(/\.\d{3}Z$/, "Z");

/**
 * Logs: stack không có Loki — log đọc qua Kubernetes API (`k8s.logs`), nên KHÔNG có công cụ web để deeplink. Trả lệnh
 * `kubectl logs` đọc đúng pod (ref.pods) hoặc Deployment của service, từ 30 phút trước thời điểm evidence. Bằng chứng
 * không có giờ (log đọc theo tail) thì lấy đầu cửa sổ incident `windowStart` (G6-17: trước đây `--since=1h` tính từ lúc
 * bấm, vô nghĩa với incident cũ); không có cả hai mới dùng `--since=1h`. Không biết namespace / pod / service thì trả
 * null (không đoán).
 */
export function kubectlLogsCommand(ev: Evidence, namespace: string | null, windowStart?: string | null): string | null {
  if (!namespace) return null;
  const pods = Array.isArray(ev.ref.pods) ? ev.ref.pods.filter((p): p is string => typeof p === "string" && !!p.trim()) : [];
  const single = str(ev.ref.pod);
  const targets = pods.length ? pods : single ? [single] : ev.service ? [`deploy/${ev.service}`] : [];
  if (!targets.length) return null;
  const t = observedMs(ev);
  const w = windowStart ? Date.parse(windowStart) : NaN;
  const since =
    t !== null
      ? ` --since-time=${isoSecond(t - WINDOW_BEFORE_MS)}`
      : Number.isFinite(w)
        ? ` --since-time=${isoSecond(w)}`
        : " --since=1h";
  return targets.map((target) => `kubectl logs -n ${namespace} ${target} --all-containers --timestamps${since}`).join("\n");
}

export function grafanaLink(ev: Evidence, urls: MonitoringUrls): ToolLink {
  if (!ev.service) {
    return {
      url: urls.grafana,
      deep: false,
      passed: [],
      notice: "Bằng chứng không gắn service, nên chỉ mở trang chủ Grafana.",
    };
  }
  const params = new URLSearchParams({ orgId: "1", "var-service": ev.service });
  const passed = ["service"];
  const t = observedMs(ev);
  if (t !== null) {
    params.set("from", String(t - WINDOW_BEFORE_MS));
    params.set("to", String(t + WINDOW_AFTER_MS));
    passed.push("khoảng thời gian");
  }
  return {
    url: `${urls.grafana}/d/${GRAFANA_SERVICE_DASHBOARD_UID}?${params.toString()}`,
    deep: true,
    passed,
    notice: t === null ? "Bằng chứng không có thời điểm quan sát, dashboard mở với khoảng thời gian mặc định." : null,
  };
}

/** Bằng chứng trạng thái pod (tool k8s.pods): đọc qua Kubernetes API, không phải log. */
export const isPodStatusEvidence = (ev: Evidence) => str(ev.ref.tool) === "k8s.pods";

/**
 * Bằng chứng trạng thái pod (`k8s.pods`): `kubectl describe pod` + event của đúng pod (không phải `kubectl logs`).
 * Pod thường đã bị xoá sau restart / rollout → UI nhắc có thể NotFound. Không biết namespace / pod thì null.
 */
export function kubectlPodCommands(ev: Evidence, namespace: string | null): string | null {
  if (!namespace) return null;
  const pods = Array.isArray(ev.ref.pods) ? ev.ref.pods.map(str).filter((p): p is string => p !== null) : [];
  const single = str(ev.ref.pod);
  const targets = single ? [single, ...pods.filter((p) => p !== single)] : pods;
  if (!targets.length) return null;
  return targets
    .flatMap((pod) => [
      `kubectl describe pod ${pod} -n ${namespace}`,
      `kubectl get events -n ${namespace} --field-selector involvedObject.name=${pod}`,
    ])
    .join("\n");
}

// ---------------- Chuỗi golden signal (ảnh hưởng người dùng, G6-17) / alert ----------------

export interface TimeRange {
  /** ISO; null / sai định dạng = không biết. */
  start: string | null;
  end: string | null;
}

const ms = (iso: string | null | undefined): number | null => {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : t;
};

/** Chuỗi g0.range_input từ độ dài khoảng (làm tròn lên phút, tối thiểu 1 phút): vd. "42m". */
export function promRangeInput(durationMs: number): string {
  return `${Math.max(1, Math.ceil(durationMs / 60_000))}m`;
}

/** Prometheus /query với `expr` đúng khoảng [start, end] (không có khoảng thì để Prometheus dùng mặc định). */
export function prometheusRangeLink(expr: string, startMs: number | null, endMs: number | null, urls: MonitoringUrls): ToolLink {
  const params = new URLSearchParams({ "g0.expr": expr, "g0.tab": "graph" });
  const passed = ["PromQL"];
  const ok = startMs !== null && endMs !== null && endMs > startMs;
  if (ok) {
    params.set("g0.range_input", promRangeInput(endMs - startMs));
    params.set("g0.end_input", promEndInput(endMs));
    passed.push("khoảng thời gian");
  }
  return {
    url: `${urls.prometheus}/query?${params.toString()}`,
    deep: true,
    passed,
    notice: ok ? null : "Không có khoảng thời gian, Prometheus dùng khoảng mặc định.",
  };
}

/** Dashboard service của Grafana (var-service + from/to epoch ms) trong khoảng [start, end]. */
export function serviceGrafanaLink(service: string | null, startMs: number | null, endMs: number | null, urls: MonitoringUrls): ToolLink {
  if (!service) {
    return { url: urls.grafana, deep: false, passed: [], notice: "Không gắn service, nên chỉ mở trang chủ Grafana." };
  }
  const params = new URLSearchParams({ orgId: "1", "var-service": service });
  const passed = ["service"];
  const ok = startMs !== null && endMs !== null && endMs > startMs;
  if (ok) {
    params.set("from", String(startMs));
    params.set("to", String(endMs));
    passed.push("khoảng thời gian");
  }
  return {
    url: `${urls.grafana}/d/${GRAFANA_SERVICE_DASHBOARD_UID}?${params.toString()}`,
    deep: true,
    passed,
    notice: ok ? null : "Không có khoảng thời gian, dashboard mở với khoảng mặc định.",
  };
}

/**
 * Card ảnh hưởng / dòng trước → sau: đúng PromQL backend đã chạy (`ImpactSeries.query`) trên đúng cửa sổ của /context
 * (window_start → window_end). Không có query thì mở trang truy vấn + lý do (không tự viết PromQL).
 */
export function impactPrometheusLink(series: Pick<ImpactSeries, "query" | "signal">, range: TimeRange, urls: MonitoringUrls): ToolLink {
  const expr = str(series.query);
  if (!expr) {
    return {
      url: `${urls.prometheus}/query`,
      deep: false,
      passed: [],
      notice: `Chuỗi ${series.signal} không kèm câu PromQL, nên chỉ mở trang truy vấn của Prometheus.`,
    };
  }
  return prometheusRangeLink(expr, ms(range.start), ms(range.end), urls);
}

export function impactGrafanaLink(series: Pick<ImpactSeries, "service">, range: TimeRange, urls: MonitoringUrls): ToolLink {
  return serviceGrafanaLink(series.service, ms(range.start), ms(range.end), urls);
}

/** Giá trị nhãn trong matcher PromQL / Alertmanager: escape `\` và `"`. */
export const quoteLabel = (v: string) => `"${v.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;

/** `{alertname="X",service="Y"}` của alert (service chỉ khi có), từ nhãn thật của alert. */
export function alertMatcher(alert: Pick<Alert, "name" | "service" | "labels">): string {
  const name = str(alert.labels?.alertname) ?? alert.name;
  const service = str(alert.labels?.service) ?? alert.service;
  const parts = [`alertname=${quoteLabel(name)}`];
  if (service) parts.push(`service=${quoteLabel(service)}`);
  return `{${parts.join(",")}}`;
}

/**
 * Alertmanager chỉ giữ alert đang firing (resolved bị xoá sau resolve_timeout) → chỉ trả link (đã lọc theo alertname +
 * service) khi alert của Alertmanager còn firing; resolved / nguồn khác → null, UI ghi lý do và trỏ sang Prometheus.
 */
export function alertmanagerLink(alert: Pick<Alert, "name" | "service" | "labels" | "status" | "source">, urls: MonitoringUrls): ToolLink | null {
  if (alert.source !== "alertmanager" || alert.status !== "firing") return null;
  return {
    url: `${urls.alertmanager}/#/alerts?filter=${encodeURIComponent(alertMatcher(alert))}`,
    deep: true,
    passed: ["alertname", ...(alert.service || alert.labels?.service ? ["service"] : [])],
    notice: null,
  };
}

/** Khoảng quanh alert: starts_at − 30' → (ends_at, còn firing thì bây giờ) + 30'. */
export function alertRange(alert: Pick<Alert, "starts_at" | "ends_at">, nowMs: number): { startMs: number | null; endMs: number | null } {
  const s = ms(alert.starts_at);
  const e = ms(alert.ends_at) ?? nowMs;
  return { startMs: s === null ? null : s - WINDOW_BEFORE_MS, endMs: s === null ? null : e + WINDOW_AFTER_MS };
}

/** Biểu thức PromQL của rule trong generatorURL (`…/graph?g0.expr=…`); host nội bộ cluster nên bỏ. Null nếu không có / lỗi. */
export function ruleExpr(generatorUrl: string | null | undefined): string | null {
  if (!generatorUrl) return null;
  try {
    const expr = new URL(generatorUrl).searchParams.get("g0.expr");
    return expr?.trim() || null;
  } catch {
    return null;
  }
}

/** Lịch sử firing của alert trên Prometheus: `ALERTS{alertname, service}` quanh khoảng firing (còn sau khi resolved). */
export function alertPrometheusLink(alert: Pick<Alert, "name" | "service" | "labels" | "starts_at" | "ends_at">, urls: MonitoringUrls, nowMs: number): ToolLink {
  const { startMs, endMs } = alertRange(alert, nowMs);
  return prometheusRangeLink(`ALERTS${alertMatcher(alert)}`, startMs, endMs, urls);
}

/**
 * G6-17: biểu thức của rule đã bắn alert (từ generatorURL), cùng khoảng quanh alert: thấy giá trị so với ngưỡng, không chỉ
 * "đã firing". Null khi alert không có generatorURL (alert cũ, PagerDuty, anomaly) → UI chỉ hiện link ALERTS.
 */
export function alertRuleLink(
  alert: Pick<Alert, "generator_url" | "starts_at" | "ends_at">,
  urls: MonitoringUrls,
  nowMs: number,
): ToolLink | null {
  const expr = ruleExpr(alert.generator_url);
  if (!expr) return null;
  const { startMs, endMs } = alertRange(alert, nowMs);
  return prometheusRangeLink(expr, startMs, endMs, urls);
}

export function alertGrafanaLink(alert: Pick<Alert, "service" | "starts_at" | "ends_at">, urls: MonitoringUrls, nowMs: number): ToolLink {
  const { startMs, endMs } = alertRange(alert, nowMs);
  return serviceGrafanaLink(alert.service, startMs, endMs, urls);
}
