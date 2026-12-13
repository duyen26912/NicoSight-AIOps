// URL công cụ giám sát + shop demo LÚC CHẠY (G4-23): GET/PUT /api/v1/settings/monitoring (backend lưu DB của từng cụm, Team Lead
// sửa trên trang Cài đặt). Trường null = mặc định http://<hostname đang mở dashboard>:<NodePort>, đúng khi mở
// dashboard qua Tailscale; mở qua domain public (nginx) thì Team Lead nhập URL của chính cụm đó.
// Một image web dùng cho mọi môi trường, nên KHÔNG nướng URL vào lúc build (NEXT_PUBLIC_*).
// NEXT_PUBLIC_USE_MOCKS=1 → giữ trong bộ nhớ tab, không gọi backend.
import { useEffect, useState, useSyncExternalStore } from "react";

import { api } from "@/lib/api";
import type { MonitoringUrls } from "@/lib/monitoring-links";
import type { LinkTarget, MonitoringSettings, MonitoringTool, MonitoringUrlsUpdate } from "@/lib/types";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export const MONITORING_TOOLS: MonitoringTool[] = ["prometheus", "grafana", "jaeger", "alertmanager"];
export const MONITORING_TOOL_LABEL: Record<MonitoringTool, string> = {
  prometheus: "Prometheus",
  grafana: "Grafana",
  jaeger: "Jaeger UI",
  alertmanager: "Alertmanager",
};
/** Shop demo: trang chủ Online Boutique (Service frontend-external), để giám khảo thấy ảnh hưởng của sự cố. */
export const SHOP_LABEL = "Shop demo (Online Boutique)";
/** Production mở shop qua nginx (infra/nginx/hieukd-tools.conf); gợi ý ở trang Cài đặt. */
export const SHOP_PUBLIC_EXAMPLE = "https://c5-ob-t060.hieukd.dev";

/** NodePort của stack giám sát và shop (infra/Makefile, infra/README.md); backend trả lại trong `default_ports`. */
export const DEFAULT_NODEPORTS: Record<LinkTarget, number> = {
  prometheus: 30090,
  grafana: 30300,
  jaeger: 30686,
  alertmanager: 30093,
  shop: 30080,
};

export const urlField = (tool: LinkTarget) => `${tool}_url` as const;

/** Mặc định của một công cụ: http://<hostname>:<NodePort> (NodePort không có TLS). IPv6 cần ngoặc vuông. */
export function defaultToolUrl(tool: LinkTarget, hostname: string, ports: Partial<Record<LinkTarget, number>> = DEFAULT_NODEPORTS): string {
  const host = hostname.includes(":") && !hostname.startsWith("[") ? `[${hostname}]` : hostname;
  return `http://${host}:${ports[tool] ?? DEFAULT_NODEPORTS[tool]}`;
}

/** URL hiệu lực của từng công cụ: giá trị đã lưu, không có thì mặc định theo hostname. */
export function resolveMonitoringUrls(settings: MonitoringSettings | null, hostname: string): MonitoringUrls {
  const pick = (tool: MonitoringTool) => {
    const saved = settings?.[urlField(tool)];
    return saved ? saved.replace(/\/+$/, "") : defaultToolUrl(tool, hostname, settings?.default_ports);
  };
  return { prometheus: pick("prometheus"), grafana: pick("grafana"), jaeger: pick("jaeger"), alertmanager: pick("alertmanager") };
}

/** URL hiệu lực của shop demo: giá trị đã lưu, không có thì http://<hostname>:30080. */
export function resolveShopUrl(settings: MonitoringSettings | null, hostname: string): string {
  const saved = settings?.shop_url;
  return saved ? saved.replace(/\/+$/, "") : defaultToolUrl("shop", hostname, settings?.default_ports);
}

/** Nối đường dẫn trong shop (vd. "/cart") vào URL gốc của shop. */
export function shopPageUrl(base: string, path: string): string {
  return path === "/" || !path ? `${base}/` : `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * Kiểm nhanh ở form (cùng luật với backend `src/models/settings.py`, backend vẫn là chốt chặn): null = hợp lệ.
 * Rỗng = dùng mặc định.
 */
export function checkMonitoringUrl(value: string): string | null {
  const v = value.trim();
  if (!v) return null;
  if (v.length > 500) return "URL dài quá 500 ký tự";
  if (/\s/.test(v)) return "URL không được chứa khoảng trắng";
  let u: URL;
  try {
    u = new URL(v);
  } catch {
    return "URL không hợp lệ (vd. http://100.64.0.10:30090)";
  }
  if (u.protocol !== "http:" && u.protocol !== "https:") return "Chỉ nhận URL http:// hoặc https://";
  if (u.username || u.password || v.split("//")[1]?.split("/")[0]?.includes("@")) return "URL không được chứa tên đăng nhập / mật khẩu";
  if (!u.hostname) return "URL thiếu tên máy chủ";
  if (u.search || u.hash || /[?#]/.test(v)) return "URL không được có query (?…) hay fragment (#…)";
  return null;
}

// ---------------- tải / lưu, dùng chung cả app ----------------
let mockSettings: MonitoringSettings = {
  prometheus_url: null,
  grafana_url: null,
  jaeger_url: null,
  alertmanager_url: null,
  shop_url: null,
  default_ports: { ...DEFAULT_NODEPORTS },
  app_namespace: "boutique",
  updated_by: null,
  updated_at: null,
};

let cached: Promise<MonitoringSettings> | null = null;
const listeners = new Set<(s: MonitoringSettings) => void>();

export function loadMonitoringSettings(): Promise<MonitoringSettings> {
  if (USE_MOCKS) return Promise.resolve(mockSettings);
  if (!cached) {
    cached = api<MonitoringSettings>("/settings/monitoring");
    cached.catch(() => {
      cached = null; // lỗi (DB không với tới, phiên hết hạn): lần sau thử lại
    });
  }
  return cached;
}

export async function saveMonitoringSettings(body: MonitoringUrlsUpdate): Promise<MonitoringSettings> {
  let saved: MonitoringSettings;
  if (USE_MOCKS) {
    const clean = (v: string | null) => (v && v.trim() ? v.trim().replace(/\/+$/, "") : null);
    saved = mockSettings = {
      ...mockSettings,
      prometheus_url: clean(body.prometheus_url),
      grafana_url: clean(body.grafana_url),
      jaeger_url: clean(body.jaeger_url),
      alertmanager_url: clean(body.alertmanager_url),
      shop_url: clean(body.shop_url),
      updated_by: "mock",
      updated_at: new Date().toISOString(),
    };
  } else {
    saved = await api<MonitoringSettings>("/settings/monitoring", { method: "PUT", body: JSON.stringify(body) });
    cached = Promise.resolve(saved);
  }
  listeners.forEach((fn) => fn(saved));
  return saved;
}

const noopSubscribe = () => () => {};
const browserHostname = () => window.location.hostname;
const serverHostname = () => null;

export type MonitoringState = { state: "loading" } | { state: "ok"; data: MonitoringSettings } | { state: "error" };

/** Cấu hình đang lưu (cập nhật ngay khi trang Cài đặt lưu). */
export function useMonitoringSettings(): MonitoringState {
  const [value, setValue] = useState<MonitoringState>({ state: "loading" });
  useEffect(() => {
    let alive = true;
    const onSaved = (data: MonitoringSettings) => alive && setValue({ state: "ok", data });
    listeners.add(onSaved);
    loadMonitoringSettings().then(onSaved, () => alive && setValue({ state: "error" }));
    return () => {
      alive = false;
      listeners.delete(onSaved);
    };
  }, []);
  return value;
}

/**
 * URL hiệu lực cho deeplink. null khi chưa chạy ở trình duyệt / đang tải. Backend lỗi → vẫn trả mặc định theo
 * hostname, để link không chết theo DB.
 */
export function useMonitoringUrls(): { urls: MonitoringUrls; namespace: string | null } | null {
  const s = useMonitoringSettings();
  // hostname chỉ có ở trình duyệt; SSR trả null nên không lệch khi hydrate.
  const hostname = useSyncExternalStore(noopSubscribe, browserHostname, serverHostname);
  if (hostname === null || s.state === "loading") return null;
  const data = s.state === "ok" ? s.data : null;
  return { urls: resolveMonitoringUrls(data, hostname), namespace: data?.app_namespace ?? null };
}

/** URL trang chủ shop demo (top bar, drawer chaos). null khi chưa chạy ở trình duyệt / đang tải. */
export function useShopUrl(): string | null {
  const s = useMonitoringSettings();
  const hostname = useSyncExternalStore(noopSubscribe, browserHostname, serverHostname);
  if (hostname === null || s.state === "loading") return null;
  return resolveShopUrl(s.state === "ok" ? s.data : null, hostname);
}
