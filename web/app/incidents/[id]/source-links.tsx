"use client";

// Icon link nhỏ sang nguồn dữ liệu (G6-17 phần 5): card Ảnh hưởng, dòng trước → sau của NicoSight, "Bằng chứng mạnh
// nhất". Link dựng bằng lib/monitoring-links (chỉ dữ liệu thật). Ở danh sách gọn chỉ hiện link trỏ ĐÚNG dữ liệu
// (deep); link chỉ mở trang chủ công cụ thì bỏ, lý do xem ở drawer bằng chứng.
import { BellIcon, ExternalLinkIcon, TerminalIcon } from "lucide-react";
import Image from "next/image";
import type { ReactNode } from "react";

import { CopyIdButton } from "@/components/copy-id-button";
import { buttonVariants } from "@/components/ui/button";
import {
  evidencePromQL,
  grafanaLink,
  impactGrafanaLink,
  impactPrometheusLink,
  isPodStatusEvidence,
  JAEGER_IN_MEMORY,
  jaegerLink,
  kubectlLogsCommand,
  kubectlPodCommands,
  prometheusLink,
  type TimeRange,
  type ToolLink,
} from "@/lib/monitoring-links";
import { useMonitoringUrls } from "@/lib/monitoring-settings";
import type { Evidence, ImpactSeries } from "@/lib/types";
import { cn } from "@/lib/utils";

export type ToolName = "prometheus" | "grafana" | "jaeger" | "alertmanager";

// Alertmanager là một phần của dự án Prometheus, không có logo riêng: dùng logo Prometheus + huy hiệu chuông để khác icon
// Prometheus ngay cạnh.
const TOOL: Record<ToolName, { name: string; logo: string; badge?: boolean }> = {
  prometheus: { name: "Prometheus", logo: "/brand/tools/prometheus.svg" },
  alertmanager: { name: "Alertmanager", logo: "/brand/tools/prometheus.svg", badge: true },
  grafana: { name: "Grafana", logo: "/brand/tools/grafana.svg" },
  jaeger: { name: "Jaeger", logo: "/brand/tools/jaeger.svg" },
};

/** Icon logo công cụ (mở tab mới); tooltip nói link mang theo gì hoặc thiếu gì. */
export function ToolIconLink({ tool, link, what, extra }: { tool: ToolName; link: ToolLink; what: string; extra?: string }) {
  const t = TOOL[tool];
  const title = [`Mở ${t.name}: ${what}`, link.deep ? `đã truyền ${link.passed.join(", ")}` : null, link.notice, extra]
    .filter(Boolean)
    .join(" · ");
  return (
    <a
      href={link.url}
      target="_blank"
      rel="noopener noreferrer"
      title={title}
      aria-label={`Mở ${t.name} (${what}, tab mới)`}
      onClick={(e) => e.stopPropagation()}
      className={cn(buttonVariants({ variant: "ghost", size: "icon-xs" }), "relative shrink-0")}
    >
      <Image src={t.logo} alt="" width={14} height={14} unoptimized className="size-3.5" />
      {t.badge ? (
        <span aria-hidden className="absolute right-0 bottom-0 flex size-2.5 items-center justify-center rounded-full bg-card ring-1 ring-border">
          <BellIcon className="size-[7px] text-foreground" strokeWidth={3} />
        </span>
      ) : null}
    </a>
  );
}

/** Prometheus (đúng PromQL backend đã chạy) + Grafana (dashboard service) trên cửa sổ của /context. */
export function ImpactLinks({ series, range, className }: { series: ImpactSeries; range: TimeRange; className?: string }) {
  const monitoring = useMonitoringUrls();
  if (!monitoring) return null;
  const prom = impactPrometheusLink(series, range, monitoring.urls);
  const graf = impactGrafanaLink(series, range, monitoring.urls);
  return (
    <span className={cn("inline-flex items-center", className)}>
      {prom.deep ? <ToolIconLink tool="prometheus" link={prom} what={`PromQL ${series.signal} của ${series.service}`} /> : null}
      {graf.deep ? <ToolIconLink tool="grafana" link={graf} what={`dashboard ${series.service}`} /> : null}
    </span>
  );
}

/**
 * Link theo loại bằng chứng: metrics → Prometheus + Grafana; traces → Jaeger (+ Prometheus nếu là cạnh service
 * graph); logs → nút copy lệnh kubectl (trạng thái pod: describe + events). `windowStart`: đầu cửa sổ incident cho
 * log không có giờ.
 */
export function EvidenceLinks({ ev, windowStart, className }: { ev: Evidence; windowStart?: string | null; className?: string }) {
  const monitoring = useMonitoringUrls();
  if (!monitoring) return null;
  const { urls, namespace } = monitoring;
  const items: ReactNode[] = [];
  if (ev.source === "metrics" || (ev.source === "traces" && evidencePromQL(ev))) {
    const prom = prometheusLink(ev, urls);
    if (prom.deep) items.push(<ToolIconLink key="prom" tool="prometheus" link={prom} what={`PromQL của ${ev.id}`} />);
  }
  if (ev.source === "metrics") {
    const graf = grafanaLink(ev, urls);
    if (graf.deep) items.push(<ToolIconLink key="graf" tool="grafana" link={graf} what={`dashboard ${ev.service ?? ""}`} />);
  }
  if (ev.source === "traces") {
    const j = jaegerLink(ev, urls);
    if (j.deep) items.push(<ToolIconLink key="jaeger" tool="jaeger" link={j} what={`trace của ${ev.id}`} extra={JAEGER_IN_MEMORY} />);
  }
  if (ev.source === "logs") {
    const pod = isPodStatusEvidence(ev);
    const cmd = pod ? kubectlPodCommands(ev, namespace) : kubectlLogsCommand(ev, namespace, windowStart);
    if (cmd) {
      items.push(
        <CopyIdButton
          key="kubectl"
          value={cmd}
          icon={TerminalIcon}
          what={pod ? `lệnh kubectl describe / get events của pod (${ev.id})` : `lệnh kubectl logs (${ev.id})`}
        />,
      );
    }
  }
  if (!items.length) return null;
  return <span className={cn("inline-flex items-center", className)}>{items}</span>;
}

/** Link mở trace trên Langfuse dùng chung (chỉ https, ẩn khi tracing tắt). */
export function LangfuseLink({ url, className }: { url: string | null | undefined; className?: string }) {
  if (!url?.startsWith("https://")) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md border border-transparent px-2 py-1 text-xs font-medium text-link transition-colors",
        "hover:border-primary/25 hover:bg-primary/10 hover:underline underline-offset-2",
        "active:border-primary/40 active:bg-primary/15",
        "focus-visible:border-primary/40 focus-visible:bg-primary/10 focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none",
        className,
      )}
    >
      Xem trên Langfuse
      <ExternalLinkIcon className="size-3.5 shrink-0" aria-hidden />
    </a>
  );
}
