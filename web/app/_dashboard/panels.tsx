// Các khối của Tổng quan theo template: "Cần Team Lead xử lý", bảng service bị ảnh hưởng, dòng thời gian hoạt động.
// Dữ liệu thật từ GET /incidents; P1–P4 suy từ severity (PRIORITY_LABEL).
import {
  ActivityIcon,
  ArrowRightIcon,
  BellIcon,
  BellOffIcon,
  BellRingIcon,
  BoxIcon,
  CheckIcon,
  CircleCheckIcon,
  CircleXIcon,
  EyeIcon,
  PartyPopperIcon,
  PlayIcon,
  SendIcon,
  SirenIcon,
  SparklesIcon,
  ZapIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import {
  CONFIDENCE_LABEL,
  incidentSummary,
  PRIORITY_CLASS,
  PRIORITY_LABEL,
  relativeTime,
  SEVERITY_LABEL,
} from "@/components/incident-display";
import { IconTile, type Tone } from "@/components/stat-card";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Incident, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SEVERITY_RANK, type ActivityItem, type ServiceStat } from "./data";

function ViewAll({ href = "/incidents" }: { href?: string }) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant: "link", size: "sm" }), "h-auto gap-1 px-0")}>
      Xem tất cả
      <ArrowRightIcon className="size-3.5" aria-hidden />
    </Link>
  );
}

function Empty({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-8 text-center text-sm text-muted-foreground">
      <Icon className="size-6 text-muted-foreground/70" aria-hidden />
      {children}
    </div>
  );
}

function PriorityBadge({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <Badge className={cn("h-6 min-w-9 rounded-md px-2 font-semibold", PRIORITY_CLASS[severity], className)} title={`Severity ${SEVERITY_LABEL[severity]}`}>
      {PRIORITY_LABEL[severity]}
    </Badge>
  );
}

// ---------- Cần Team Lead xử lý ----------

/** Mô tả kết luận AI có sẵn trong GET /incidents (root cause + độ tin cậy); chi tiết đề xuất xem ở màn chi tiết. */
function aiNote(inc: Incident): string {
  if (!inc.root_cause) return "Đề xuất đang chờ Team Lead duyệt.";
  const conf = inc.confidence ? ` · độ tin cậy ${CONFIDENCE_LABEL[inc.confidence]}` : "";
  return `AI xác định root cause ${inc.root_cause}${conf}; đề xuất khắc phục đang chờ duyệt.`;
}

export function PendingApprovalsCard({ items, now }: { items: Incident[]; now: number }) {
  return (
    <Card className="gap-0 border-warning/30 bg-warning/5 py-0 ring-warning/30">
      <CardHeader className="border-b border-warning/20 py-4">
        <div className="flex items-start gap-3">
          <IconTile icon={ZapIcon} tone="warning" className="size-10 bg-warning/15" />
          <div className="min-w-0">
            <CardTitle className="text-base font-semibold">Cần Team Lead xử lý</CardTitle>
            <CardDescription>Incident có đề xuất hành động và đang chờ phê duyệt</CardDescription>
          </div>
        </div>
        <CardAction className="self-center">
          <Badge className="h-7 rounded-lg bg-warning/15 px-3 text-sm font-semibold text-warning">{items.length} cần duyệt</Badge>
        </CardAction>
      </CardHeader>
      <CardContent className="bg-card px-0">
        {items.length ? (
          <ul className="divide-y">
            {items.map((inc) => {
              const href = `/incidents/${encodeURIComponent(inc.id)}`;
              return (
                <li key={inc.id} className="grid items-center gap-x-4 gap-y-2 px-4 py-3 md:grid-cols-[auto_minmax(0,14rem)_minmax(0,1fr)_auto]">
                  <PriorityBadge severity={inc.severity} className="hidden md:inline-flex" />
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 truncate font-medium">
                      <PriorityBadge severity={inc.severity} className="md:hidden" />
                      {incidentSummary(inc) ?? inc.id}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      <span className="font-mono">{inc.id}</span> · {relativeTime(inc.opened_at, now)}
                    </p>
                  </div>
                  <p className="text-sm text-muted-foreground md:line-clamp-2">{aiNote(inc)}</p>
                  <div className="flex gap-2">
                    <Link href={href} className={cn(buttonVariants({ variant: "outline", size: "lg" }), "bg-card")}>
                      <EyeIcon aria-hidden />
                      Xem chi tiết
                    </Link>
                    {/* Duyệt trên màn chi tiết: người duyệt xem đủ dry-run / blast radius / rollback trước khi Accept (HITL). */}
                    <Link href={`${href}#quyet-dinh`} className={cn(buttonVariants({ size: "lg" }), "px-4")}>
                      <CheckIcon aria-hidden />
                      Duyệt
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <Empty icon={PartyPopperIcon}>Không có đề xuất nào đang chờ duyệt.</Empty>
        )}
      </CardContent>
    </Card>
  );
}

// ---------- Service bị ảnh hưởng nhiều nhất ----------

const RANK_CLASS = ["bg-warning/15 text-warning", "bg-muted text-muted-foreground", "bg-high/15 text-high"];

const IMPACT_CLASS: Record<Severity, string> = {
  critical: "bg-critical/10 text-critical",
  error: "bg-high/10 text-high",
  warning: "bg-warning/10 text-warning",
  info: "bg-info/10 text-info",
};

/** Mức ảnh hưởng = severity cao nhất của service, kèm số incident ở mức đó (vd. "2 Critical"). */
function impact(s: ServiceStat): { severity: Severity; count: number } {
  const severity = (Object.keys(s.bySeverity) as Severity[])
    .filter((k) => s.bySeverity[k] > 0)
    .sort((a, b) => SEVERITY_RANK[a] - SEVERITY_RANK[b])[0] ?? "info";
  return { severity, count: s.bySeverity[severity] };
}

export function TopServicesCard({ services, rangeLabel }: { services: ServiceStat[]; rangeLabel: string }) {
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardTitle className="text-base font-semibold">Service bị ảnh hưởng nhiều nhất</CardTitle>
        <CardDescription>Theo số incident · {rangeLabel.toLowerCase()}</CardDescription>
        <CardAction>
          <ViewAll />
        </CardAction>
      </CardHeader>
      <CardContent>
        {services.length ? (
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-10 pl-3 text-xs text-muted-foreground">#</TableHead>
                <TableHead className="w-full text-xs text-muted-foreground">Service</TableHead>
                <TableHead className="text-center text-xs text-muted-foreground">Incidents</TableHead>
                <TableHead className="pr-3 text-xs text-muted-foreground">Mức độ ảnh hưởng</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {services.map((s, i) => {
                const imp = impact(s);
                return (
                  <TableRow key={s.service}>
                    <TableCell className="pl-3">
                      <span
                        className={cn(
                          "flex size-6 items-center justify-center rounded-full text-xs font-semibold tabular-nums",
                          RANK_CLASS[i] ?? "text-muted-foreground",
                        )}
                      >
                        {i + 1}
                      </span>
                    </TableCell>
                    {/* max-w-0 + w-full ở header: cột Service co theo chỗ trống, tên dài cắt "…" thay vì tràn ngang. */}
                    <TableCell className="max-w-0">
                      <Link
                        href={`/incidents?service=${encodeURIComponent(s.service)}`}
                        className="flex min-w-0 items-center gap-2.5 font-medium underline-offset-4 hover:underline"
                        title={s.service}
                      >
                        <IconTile icon={BoxIcon} tone="primary" className="size-7 rounded-full [&_svg]:size-3.5" />
                        <span className="truncate font-mono text-sm">{s.service}</span>
                      </Link>
                    </TableCell>
                    <TableCell className="text-center font-semibold tabular-nums">{s.incidents}</TableCell>
                    <TableCell className="pr-3">
                      <Badge className={cn("rounded-md font-semibold", IMPACT_CLASS[imp.severity])}>
                        {imp.count} {SEVERITY_LABEL[imp.severity]}
                      </Badge>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : (
          <Empty icon={BoxIcon}>Chưa có service nào bị ảnh hưởng trong khoảng này.</Empty>
        )}
      </CardContent>
    </Card>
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

const PRIORITY_TEXT: Record<Severity, string> = {
  critical: "text-critical",
  error: "text-high",
  warning: "text-warning",
  info: "text-info",
};

const hhmm = (iso: string) => {
  const d = new Date(iso);
  return `${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}`;
};

export function ActivityCard({ items, now, rangeLabel }: { items: ActivityItem[]; now: number; rangeLabel: string }) {
  const shown = items; // hiện đủ mọi sự kiện trong khoảng đã chọn — khối cao theo nội dung, không cuộn trong
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardTitle className="text-base font-semibold">Hoạt động gần đây</CardTitle>
        <CardDescription>
          {shown.length} sự kiện từ mọi incident · {rangeLabel.toLowerCase()}
        </CardDescription>
        <CardAction>
          <ViewAll />
        </CardAction>
      </CardHeader>
      <CardContent>
        {shown.length ? (
          // Trục thời gian: một đường dọc liền (before:) chạy qua cột chấm; cột giờ 2.5rem + gap 0.5rem + nửa cột chấm 0.75rem → tâm 3.75rem.
          <ol className="relative space-y-1 before:absolute before:top-4 before:bottom-4 before:left-[3.75rem] before:w-px before:bg-border">
            {shown.map((it, i) => {
              const { icon, tone } = eventMeta(it.event.kind);
              return (
                <li key={`${it.incidentId}-${it.event.at}-${i}`} className="grid grid-cols-[2.5rem_1.5rem_auto_minmax(0,1fr)] items-start gap-x-2">
                  <time dateTime={it.event.at} className="pt-2.5 text-xs text-muted-foreground tabular-nums">
                    {hhmm(it.event.at)}
                  </time>
                  <span className="relative z-10 mt-3.5 size-2 justify-self-center rounded-full bg-muted-foreground/40 ring-4 ring-card" aria-hidden />
                  <IconTile icon={icon} tone={tone} className="size-9 rounded-full [&_svg]:size-4" />
                  <Link
                    href={`/incidents/${encodeURIComponent(it.incidentId)}`}
                    className="ml-1 min-w-0 rounded-lg px-2 py-1 transition-colors outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50"
                  >
                    <p className="truncate text-sm font-medium" title={it.event.message}>
                      {it.event.message}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      <span className="font-mono">{it.incidentId}</span> ·{" "}
                      <span className={cn("font-semibold", PRIORITY_TEXT[it.severity])}>
                        {PRIORITY_LABEL[it.severity]}
                      </span>{" "}
                      · {relativeTime(it.event.at, now)}
                    </p>
                  </Link>
                </li>
              );
            })}
          </ol>
        ) : (
          <Empty icon={ActivityIcon}>Chưa có hoạt động nào trong khoảng này.</Empty>
        )}
      </CardContent>
    </Card>
  );
}
