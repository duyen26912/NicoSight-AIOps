// Deeplink sang công cụ giám sát của cụm (NodePort, xem infra/Makefile · infra/README.md) cho drawer Evidence.
// Nguyên tắc: chỉ dùng dữ liệu evidence THẬT. Không tự viết PromQL, không đoán panel. Thiếu dữ liệu → mở trang
// của công cụ và trả kèm lý do để UI báo rõ.
//
// Đã kiểm tra với hệ thống đang chạy (23/11/2026):
// - Prometheus 3.15.1: trang /query đọc g0.expr · g0.tab (graph|table) · g0.range_input (vd. "1h") ·
//   g0.end_input (UTC "YYYY-MM-DD HH:mm:ss") — đúng tên tham số trong bundle UI của chính server.
// - Grafana 13.2.4: dashboard "Online Boutique · Service" uid `aiops-service-detail`, biến `service`
//   (infra/dashboards/aiops-service-detail.json); from/to nhận epoch ms. Grafana bắt đăng nhập và giữ
//   đường dẫn đích qua `redirectTo`, nên deeplink vẫn tới đúng chỗ sau khi đăng nhập.
import type { Evidence } from "@/lib/types";

// NEXT_PUBLIC_* được gắn lúc `next build`; mặc định theo cụm hiện tại (IP Tailscale có thể đổi theo máy).
export const PROMETHEUS_URL = (process.env.NEXT_PUBLIC_PROMETHEUS_URL || "http://100.116.60.61:30090").replace(/\/$/, "");
export const GRAFANA_URL = (process.env.NEXT_PUBLIC_GRAFANA_URL || "http://100.116.60.61:30300").replace(/\/$/, "");
export const ALERTMANAGER_URL = (process.env.NEXT_PUBLIC_ALERTMANAGER_URL || "http://100.116.60.61:30093").replace(/\/$/, "");
// Jaeger UI (NodePort 30686). Route đã kiểm tra trong bundle UI của chính server: /trace/:id và
// /search?service&operation&start&end (micro-giây)&lookback=custom&limit.
export const JAEGER_URL = (process.env.NEXT_PUBLIC_JAEGER_URL || "http://100.116.60.61:30686").replace(/\/$/, "");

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

/** PromQL do tool đã chạy, chỉ khi evidence thật sự mang theo (`ref.query`). */
export function evidencePromQL(ev: Evidence): string | null {
  const q = ev.ref.query;
  return typeof q === "string" && q.trim() ? q.trim() : null;
}

export function prometheusLink(ev: Evidence): ToolLink {
  const expr = evidencePromQL(ev);
  if (!expr) {
    const tool = typeof ev.ref.tool === "string" ? ev.ref.tool : "không rõ";
    return {
      url: `${PROMETHEUS_URL}/query`,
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
    url: `${PROMETHEUS_URL}/query?${params.toString()}`,
    deep: true,
    passed,
    notice: t === null ? "Bằng chứng không có thời điểm quan sát, Prometheus dùng khoảng thời gian mặc định." : null,
  };
}

const str = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);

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
  return { label: ev.source === "metrics" ? "PromQL" : ev.source === "logs" ? "Truy vấn log" : "Truy vấn", value: q, key: "query" };
}

export function jaegerLink(ev: Evidence): ToolLink {
  const traceId = evidenceTraceId(ev);
  if (traceId) {
    return { url: `${JAEGER_URL}/trace/${encodeURIComponent(traceId)}`, deep: true, passed: ["Trace ID"], notice: null };
  }
  const service = str(ev.ref.service) ?? ev.service;
  if (!service) {
    return { url: JAEGER_URL, deep: false, passed: [], notice: "Bằng chứng không có Trace ID hay service, nên chỉ mở trang chủ Jaeger." };
  }
  const params = new URLSearchParams({ service, limit: "20" });
  const passed = ["service"];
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
  return {
    url: `${JAEGER_URL}/search?${params.toString()}`,
    deep: true,
    passed,
    notice: "Bằng chứng không kèm Trace ID, nên mở trang tìm trace theo service.",
  };
}

/**
 * Logs → Grafana Explore (Loki). Repo chưa cấu hình Loki và API datasource của Grafana bắt đăng nhập, nên KHÔNG biết
 * uid datasource Loki → không dựng sẵn pane/LogQL (tránh link sai). Mở trang Explore + chỉ dẫn lọc theo pod/service.
 */
export function grafanaLogsLink(ev: Evidence): ToolLink {
  const pods = ev.ref.pods ?? ev.ref.pod;
  const target = Array.isArray(pods) && pods.length ? `pod ${pods.join(", ")}` : str(pods) ? `pod ${str(pods)}` : ev.service ? `service ${ev.service}` : null;
  return {
    url: `${GRAFANA_URL}/explore`,
    deep: false,
    passed: [],
    notice: `Mở Grafana Explore: chọn datasource Loki${target ? `, lọc theo ${target}` : ""}.`,
  };
}

export function grafanaLink(ev: Evidence): ToolLink {
  if (!ev.service) {
    return {
      url: GRAFANA_URL,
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
    url: `${GRAFANA_URL}/d/${GRAFANA_SERVICE_DASHBOARD_UID}?${params.toString()}`,
    deep: true,
    passed,
    notice: t === null ? "Bằng chứng không có thời điểm quan sát, dashboard mở với khoảng thời gian mặc định." : null,
  };
}
