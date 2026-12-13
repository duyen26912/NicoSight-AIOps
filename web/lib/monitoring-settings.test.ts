// G4-23: URL công cụ giám sát lúc chạy — mặc định theo hostname đang mở dashboard, giá trị Team Lead lưu thắng,
// không còn IP / NEXT_PUBLIC_*_URL nướng vào image.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import {
  checkMonitoringUrl,
  DEFAULT_NODEPORTS,
  defaultToolUrl,
  resolveMonitoringUrls,
  resolveShopUrl,
  shopPageUrl,
} from "@/lib/monitoring-settings";
import type { MonitoringSettings } from "@/lib/types";

const empty: MonitoringSettings = {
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

describe("resolveMonitoringUrls", () => {
  it("defaults to http://<hostname>:<NodePort> of the cluster serving the dashboard", () => {
    expect(resolveMonitoringUrls(empty, "100.64.0.7")).toEqual({
      prometheus: "http://100.64.0.7:30090",
      grafana: "http://100.64.0.7:30300",
      jaeger: "http://100.64.0.7:30686",
      alertmanager: "http://100.64.0.7:30093",
    });
  });
  it("saved values win; NodePorts come from the backend", () => {
    const u = resolveMonitoringUrls(
      { ...empty, grafana_url: "https://grafana.example.vn/", default_ports: { ...DEFAULT_NODEPORTS, jaeger: 31686 } },
      "dash.example.vn",
    );
    expect(u.grafana).toBe("https://grafana.example.vn");
    expect(u.jaeger).toBe("http://dash.example.vn:31686");
  });
  it("backend unreachable (null) still gives working defaults", () => {
    expect(resolveMonitoringUrls(null, "localhost").prometheus).toBe("http://localhost:30090");
  });
  it("brackets IPv6 hostnames", () => {
    expect(defaultToolUrl("grafana", "fd7a:115c::1")).toBe("http://[fd7a:115c::1]:30300");
  });
});

describe("shop demo URL", () => {
  it("defaults to the frontend-external NodePort 30080", () => {
    expect(resolveShopUrl(empty, "100.64.0.7")).toBe("http://100.64.0.7:30080");
    expect(resolveShopUrl(null, "localhost")).toBe("http://localhost:30080");
  });
  it("older backend without a shop port still falls back to 30080", () => {
    const { prometheus, grafana, jaeger, alertmanager } = DEFAULT_NODEPORTS;
    expect(resolveShopUrl({ ...empty, default_ports: { prometheus, grafana, jaeger, alertmanager } }, "h")).toBe("http://h:30080");
  });
  it("saved public URL wins, trailing slash dropped; pages join cleanly", () => {
    const base = resolveShopUrl({ ...empty, shop_url: "https://c5-ob-t060.hieukd.dev/" }, "dash.example.vn");
    expect(base).toBe("https://c5-ob-t060.hieukd.dev");
    expect(shopPageUrl(base, "/")).toBe("https://c5-ob-t060.hieukd.dev/");
    expect(shopPageUrl(base, "/cart")).toBe("https://c5-ob-t060.hieukd.dev/cart");
  });
});

describe("checkMonitoringUrl (same rules as the backend; backend still decides)", () => {
  it.each(["", "  ", "http://100.64.0.10:30090", "https://grafana.example.vn/sub/path"])("accepts %j", (v) => {
    expect(checkMonitoringUrl(v)).toBeNull();
  });
  it.each([
    "javascript:alert(1)",
    "data:text/html,x",
    "ftp://host",
    "http://admin:secret@host:30090",
    "http://@host",
    "http://host:30090/?a=1",
    "http://host:30090/#x",
    "http://host/a b",
    "100.64.0.10:30090",
  ])("rejects %j", (v) => {
    expect(checkMonitoringUrl(v)).not.toBeNull();
  });
});

describe("no build-time monitoring URLs left in web/", () => {
  const root = join(__dirname, "..");
  const files: string[] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      if (name === "node_modules" || name === ".next" || name.startsWith(".")) continue;
      const p = join(dir, name);
      if (statSync(p).isDirectory()) walk(p);
      else if (/\.(ts|tsx|mjs|js|json)$/.test(name) && !name.endsWith(".test.ts")) files.push(p);
    }
  };
  walk(root);

  it("has no hard-coded cluster IP and no NEXT_PUBLIC_*_URL for monitoring tools", () => {
    const offenders = files.filter((f) => {
      const text = readFileSync(f, "utf8");
      return text.includes("100.116.60.61") || /NEXT_PUBLIC_(PROMETHEUS|GRAFANA|JAEGER|ALERTMANAGER)_URL/.test(text);
    });
    expect(offenders).toEqual([]);
  });
});
