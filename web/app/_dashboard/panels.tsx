// Các khối của Tổng quan (template: Deal Pipeline · Top Reps · Upcoming Tasks · Recent Activity),
// ánh xạ sang dữ liệu incident thật: tiến trình xử lý · service bị ảnh hưởng · việc cần xử lý · hoạt động gần đây.
// Trên desktop mỗi khối giãn theo ô lưới (h-full) và cuộn bên trong bằng ScrollArea — trang không cuộn.
import {
  ActivityIcon,
  BellIcon,
  BellOffIcon,
  BellRingIcon,
  CircleCheckIcon,
  CircleHelpIcon,
  CircleXIcon,
  PartyPopperIcon,
  PlayIcon,
  SendIcon,
  ServerIcon,
  ShieldCheckIcon,
  SirenIcon,
  SparklesIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { StatusBadge } from "@/components/incident-badges";
import { incidentSummary, relativeTime } from "@/components/incident-display";
import { IconTile, type Tone } from "@/components/stat-card";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { Incident, IncidentStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

import type { ActivityItem, PipelineStage, ServiceStat } from "./data";

/** Số dòng hoạt động hiển thị (cuộn trong khối). */
const ACTIVITY_LIMIT = 20;

const BAR: Record<Tone, string> = {
  primary: "bg-primary",
  info: "bg-info",
  success: "bg-success",
  warning: "bg-warning",
  critical: "bg-critical",
  high: "bg-high",
  progress: "bg-progress",
  neutral: "bg-muted-foreground/40",
};

/** Khung khối: card giãn hết ô lưới, phần thân cuộn bên trong. */
function Panel({
  title,
  description,
  action,
  className,
  children,
}: {
  title: string;
  description: ReactNode;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card className={cn("gap-3 lg:h-full lg:min-h-0", className)}>
      <CardHeader className="shrink-0">
        <CardTitle className="text-base font-semibold">{title}</CardTitle>
        <CardDescription className="truncate">{description}</CardDescription>
        {action ? <CardAction>{action}</CardAction> : null}
      </CardHeader>
      <ScrollArea className="min-h-0 flex-1">{children}</ScrollArea>
    </Card>
  );
}

function ViewAll({ href = "/incidents", children = "Xem tất cả" }: { href?: string; children?: ReactNode }) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant: "link", size: "sm" }), "h-auto px-0")}>
      {children}
    </Link>
  );
}

function Empty({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-6 text-center text-sm text-muted-foreground">
      <Icon className="size-6 text-muted-foreground/70" aria-hidden />
      {children}
    </div>
  );
}

// ---------- Tiến trình xử lý ----------

const STAGE_TONE: Record<string, Tone> = {
  triage: "info",
  uncertain: "warning",
  awaiting: "high",
  executing: "progress",
  resolved: "success",
  closed: "neutral",
};

export function PipelineCard({
  stages,
  total,
  rangeLabel,
  className,
}: {
  stages: PipelineStage[];
  total: number;
  rangeLabel: string;
  className?: string;
}) {
  const resolved = stages.find((s) => s.key === "resolved")?.count ?? 0;
  const max = Math.max(1, ...stages.map((s) => s.count));
  return (
    <Panel
      className={className}
      title="Tiến trình xử lý"
      description={`${total} incident mở trong ${rangeLabel.toLowerCase()}`}
      action={
        <div className="text-right leading-tight">
          <p className="text-[11px] text-muted-foreground">Tỉ lệ đã xử lý</p>
          <p className="text-xl font-semibold text-primary tabular-nums">{total ? `${Math.round((resolved / total) * 100)}%` : "—"}</p>
        </div>
      }
    >
      {/* Một lưới chung cho mọi dòng (li = contents): cột nhãn rộng theo nhãn dài nhất, không cắt chữ. */}
      <ul className="grid grid-cols-[max-content_minmax(3rem,1fr)_1.5rem] items-center gap-x-3 gap-y-2.5 px-4 text-sm lg:gap-y-2">
        {stages.map((s) => (
          <li key={s.key} className="contents">
            <span className="truncate text-muted-foreground" title={s.label}>
              {s.label}
            </span>
            <span className="h-2 rounded-full bg-muted" aria-hidden>
              <span
                className={cn("block h-2 rounded-full transition-[width]", BAR[STAGE_TONE[s.key] ?? "primary"])}
                style={{ width: s.count ? `${Math.max(4, (s.count / max) * 100)}%` : 0 }}
              />
            </span>
            <span className="text-right font-semibold tabular-nums">{s.count}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

// ---------- Service bị ảnh hưởng nhiều nhất ----------

const RANK_CLASS = ["bg-warning/15 text-warning", "bg-muted text-muted-foreground", "bg-high/15 text-high"];

export function TopServicesCard({
  services,
  rangeLabel,
  className,
}: {
  services: ServiceStat[];
  rangeLabel: string;
  className?: string;
}) {
  return (
    <Panel
      className={className}
      title="Service bị ảnh hưởng nhiều nhất"
      description={`Theo số incident · ${rangeLabel.toLowerCase()}`}
      action={<ViewAll />}
    >
      {services.length ? (
        <ol className="divide-y px-4">
          {services.map((s, i) => (
            <li key={s.service} className="flex items-center gap-3 py-2 first:pt-0 last:pb-1">
              <span
                className={cn(
                  "flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums",
                  RANK_CLASS[i] ?? "text-muted-foreground",
                )}
              >
                {i + 1}
              </span>
              <IconTile icon={ServerIcon} tone="primary" className="size-8 rounded-full [&_svg]:size-4" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-mono text-sm font-medium">{s.service}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {s.rootCause ? `${s.rootCause} lần là root cause` : "Bị ảnh hưởng lan truyền"}
                  {s.critical ? <span className="font-medium text-critical"> · {s.critical} critical</span> : null}
                </p>
              </div>
              <div className="w-14 shrink-0 text-right">
                <p className="text-[11px] text-muted-foreground">Incident</p>
                <p className="text-sm font-semibold tabular-nums">{s.incidents}</p>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <Empty icon={ServerIcon}>Chưa có service nào bị ảnh hưởng trong khoảng này.</Empty>
      )}
    </Panel>
  );
}

// ---------- Cần xử lý ----------

const ACTION_META: Partial<Record<IncidentStatus, { icon: LucideIcon; tone: Tone; hint: string }>> = {
  awaiting_approval: { icon: ShieldCheckIcon, tone: "warning", hint: "Chờ Team Lead duyệt đề xuất" },
  uncertain: { icon: CircleHelpIcon, tone: "info", hint: "AI không chắc — SRE điều tra" },
  failed: { icon: CircleXIcon, tone: "critical", hint: "Thực thi thất bại — cần người xử lý" },
};

const ROW_LINK =
  "flex items-center gap-3 rounded-lg px-2 py-1.5 transition-colors outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50";

export function ActionItemsCard({ items, now, className }: { items: Incident[]; now: number; className?: string }) {
  return (
    <Panel
      className={className}
      title="Cần xử lý"
      description={`${items.length} incident đang chờ người quyết định`}
      action={<ViewAll />}
    >
      {items.length ? (
        <ul className="space-y-0.5 px-2">
          {items.map((inc) => {
            const meta = ACTION_META[inc.status] ?? { icon: SirenIcon, tone: "neutral" as Tone, hint: "" };
            return (
              <li key={inc.id}>
                <Link href={`/incidents/${encodeURIComponent(inc.id)}`} className={ROW_LINK}>
                  <IconTile icon={meta.icon} tone={meta.tone} className="size-9" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{incidentSummary(inc) ?? inc.id}</p>
                    <p className="truncate text-xs text-muted-foreground">
                      <span className="font-mono">{inc.id}</span> · {meta.hint}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <StatusBadge status={inc.status} />
                    <span className="text-xs text-muted-foreground">{relativeTime(inc.opened_at, now)}</span>
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty icon={PartyPopperIcon}>Không có incident nào cần xử lý.</Empty>
      )}
    </Panel>
  );
}

// ---------- Hoạt động gần đây ----------

function eventMeta(kind: string): { icon: LucideIcon; tone: Tone } {
  if (kind === "incident_opened") return { icon: SirenIcon, tone: "critical" };
  if (kind === "incident_resolved") return { icon: CircleCheckIcon, tone: "success" };
  if (kind === "alert_firing") return { icon: BellRingIcon, tone: "high" };
  if (kind === "alert_resolved") return { icon: BellOffIcon, tone: "success" };
  if (kind.startsWith("alert_")) return { icon: BellIcon, tone: "info" };
  if (kind.startsWith("rca_")) return { icon: SparklesIcon, tone: "primary" };
  if (kind === "proposal_rejected" || kind === "proposal_expired") return { icon: CircleXIcon, tone: "neutral" };
  if (kind.startsWith("proposal_")) return { icon: SendIcon, tone: "warning" };
  if (kind.startsWith("execution_")) return { icon: PlayIcon, tone: "progress" };
  return { icon: ActivityIcon, tone: "neutral" };
}

export function ActivityCard({ items, now, className }: { items: ActivityItem[]; now: number; className?: string }) {
  const shown = items.slice(0, ACTIVITY_LIMIT);
  return (
    <Panel
      className={className}
      title="Hoạt động gần đây"
      description={`${shown.length} sự kiện mới nhất từ mọi incident`}
      action={<ViewAll />}
    >
      {shown.length ? (
        <ul className="space-y-0.5 px-2">
          {shown.map((it, i) => {
            const { icon, tone } = eventMeta(it.event.kind);
            return (
              <li key={`${it.incidentId}-${it.event.at}-${i}`}>
                <Link href={`/incidents/${encodeURIComponent(it.incidentId)}`} className={cn(ROW_LINK, "items-start")}>
                  <IconTile icon={icon} tone={tone} className="size-8 rounded-full [&_svg]:size-4" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm" title={it.event.message}>
                      {it.event.message}
                    </p>
                    <p className="font-mono text-xs text-muted-foreground">{it.incidentId}</p>
                  </div>
                  <span className="shrink-0 pt-0.5 text-xs whitespace-nowrap text-muted-foreground">
                    {relativeTime(it.event.at, now)}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty icon={ActivityIcon}>Chưa có hoạt động nào.</Empty>
      )}
    </Panel>
  );
}
