// Các khối của Tổng quan: "Cần Team Lead xử lý", bảng service bị ảnh hưởng, dòng thời gian hoạt động.
// Unslop: icon theo màu chữ phụ (16px), không ô icon / huy chương màu; màu chỉ còn ở badge severity và chấm trạng thái.
// Dữ liệu thật từ GET /incidents; severity hiển thị đúng enum backend qua SeverityBadge / SeverityText (spec F5).
// Hai khối danh sách phân trang 5 dòng / trang bằng TablePagination chung (như Incidents / Audit / Chaos).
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
  ClockIcon,
  HashIcon,
  EyeIcon,
  PlayIcon,
  ScanSearchIcon,
  SendIcon,
  SirenIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { SeverityBadge, SeverityText } from "@/components/incident-badges";
import { CONFIDENCE_LABEL, incidentSummary, relativeTime, SEVERITY_LABEL } from "@/components/incident-display";
import type { Tone } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { MetaItem } from "@/components/update-status";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Incident, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

import { rangePhrase, SEVERITY_RANK, type ActivityItem, type ServiceStat } from "./data";

function ViewAll({ href = "/incidents" }: { href?: string }) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant: "link", size: "sm" }), "h-auto gap-1 px-0")}>
      Xem tất cả
      <ArrowRightIcon className="size-3.5" aria-hidden />
    </Link>
  );
}

/** Số dòng mỗi trang của 2 khối danh sách. */
const LIST_PAGE_SIZE = 5;

/** Header khối danh sách: tiêu đề + mô tả (không icon), "Xem tất cả" bên phải. */
function ListHeader({ title, description }: { title: string; description: ReactNode }) {
  return (
    <CardHeader>
      <div className="min-w-0">
        <CardTitle className="text-base font-medium">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </div>
      <CardAction>
        <ViewAll />
      </CardAction>
    </CardHeader>
  );
}

/** Nút sửa của trạng thái rỗng khi lọc theo khoảng thời gian: chuyển sang "Toàn bộ". */
function ShowAllTime({ onClick }: { onClick?: () => void }) {
  if (!onClick) return null;
  return (
    <Button variant="outline" size="sm" onClick={onClick}>
      Xem toàn bộ thời gian
    </Button>
  );
}

// ---------- Cần Team Lead xử lý ----------

/** Mô tả kết luận AI có sẵn trong GET /incidents (root cause + độ tin cậy); chi tiết đề xuất xem ở màn chi tiết. */
function aiNote(inc: Incident): string {
  if (!inc.root_cause) return "Đề xuất đang chờ Team Lead duyệt.";
  const conf = inc.confidence ? ` (độ tin cậy ${CONFIDENCE_LABEL[inc.confidence]})` : "";
  return `AI xác định root cause ${inc.root_cause}${conf}, đề xuất khắc phục đang chờ duyệt.`;
}

export function PendingApprovalsCard({ items, now }: { items: Incident[]; now: number }) {
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <div className="min-w-0">
          <CardTitle className="text-base font-medium">Cần Team Lead xử lý</CardTitle>
          <CardDescription>Incident có đề xuất hành động và đang chờ phê duyệt</CardDescription>
        </div>
        <CardAction className="self-center text-sm text-muted-foreground tabular-nums">
          {items.length} đề xuất chờ duyệt
        </CardAction>
      </CardHeader>
      <CardContent className="px-0">
        {items.length ? (
          <ul className="divide-y">
            {items.map((inc) => {
              const href = `/incidents/${encodeURIComponent(inc.id)}`;
              return (
                <li key={inc.id} className="grid items-center gap-x-4 gap-y-2 px-4 py-3 md:grid-cols-[auto_minmax(0,14rem)_minmax(0,1fr)_auto]">
                  <SeverityBadge severity={inc.severity} tone="soft" className="hidden md:inline-flex" />
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 truncate font-medium">
                      <span className="size-2 shrink-0 rounded-full bg-warning" title="Chờ duyệt" aria-hidden />
                      <SeverityBadge severity={inc.severity} tone="soft" className="md:hidden" />
                      {incidentSummary(inc) ?? inc.id}
                    </p>
                    <p className="flex min-w-0 items-center gap-x-3 truncate text-xs text-muted-foreground">
                      <MetaItem icon={HashIcon}>
                        <span className="font-mono">{inc.id}</span>
                      </MetaItem>
                      <MetaItem icon={ClockIcon}>{relativeTime(inc.opened_at, now)}</MetaItem>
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
          <EmptyState icon={CircleCheckIcon} className="py-8">
            Không có đề xuất nào đang chờ duyệt.
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

// ---------- Service bị ảnh hưởng nhiều nhất ----------

/** Mức ảnh hưởng = severity cao nhất trong các incident của service (kèm số incident ở mức đó cho tooltip). */
function impact(s: ServiceStat): { severity: Severity; count: number } {
  const severity = (Object.keys(s.bySeverity) as Severity[])
    .filter((k) => s.bySeverity[k] > 0)
    .sort((a, b) => SEVERITY_RANK[a] - SEVERITY_RANK[b])[0] ?? "info";
  return { severity, count: s.bySeverity[severity] };
}

export function TopServicesCard({
  services,
  rangeLabel,
  onShowAllTime,
}: {
  services: ServiceStat[];
  rangeLabel: string;
  /** Có khi đang lọc theo khoảng thời gian (≠ Toàn bộ): thao tác sửa cho trạng thái rỗng. */
  onShowAllTime?: () => void;
}) {
  // Đổi khoảng thời gian → về trang 1; dữ liệu poll về giữ nguyên trang (tự lùi nếu trang không còn).
  const { pageRows, ...pager } = usePagination(services, LIST_PAGE_SIZE, rangeLabel);
  return (
    <Card className={cn("gap-3", services.length && "pb-0")}>
      <ListHeader title="Service bị ảnh hưởng" description={`Xếp theo số incident ${rangePhrase(rangeLabel)}`} />
      <CardContent className="flex-1">
        {services.length ? (
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-10 pl-3 text-xs text-muted-foreground">#</TableHead>
                <TableHead className="w-full text-xs text-muted-foreground">Service</TableHead>
                <TableHead className="text-center text-xs text-muted-foreground">Incidents</TableHead>
                <TableHead className="pr-3 text-center text-xs text-muted-foreground">Mức độ ảnh hưởng</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {pageRows.map((s, i) => {
                const rank = pager.start + i; // xếp hạng liên tục qua các trang
                const imp = impact(s);
                return (
                  <TableRow key={s.service}>
                    <TableCell className="pl-3">
                      <span className="font-mono text-xs text-muted-foreground tabular-nums">{rank + 1}</span>
                    </TableCell>
                    {/* max-w-0 + w-full ở header: cột Service co theo chỗ trống, tên dài cắt "…" thay vì tràn ngang. */}
                    <TableCell className="max-w-0">
                      <Link
                        href={`/incidents?service=${encodeURIComponent(s.service)}`}
                        className="flex min-w-0 items-center gap-2.5 font-medium underline-offset-4 hover:underline"
                        title={s.service}
                      >
                        <BoxIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                        <span className="truncate text-sm">{s.service}</span>
                      </Link>
                    </TableCell>
                    <TableCell className="text-center font-medium tabular-nums">{s.incidents}</TableCell>
                    <TableCell className="pr-3 text-center">
                      <SeverityBadge
                        severity={imp.severity}
                        tone="soft"
                        title={`${imp.count} incident mức ${SEVERITY_LABEL[imp.severity]}`}
                      />
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : (
          <EmptyState icon={BoxIcon} className="py-8" action={<ShowAllTime onClick={onShowAllTime} />}>
            Chưa có service nào bị ảnh hưởng trong khoảng này.
          </EmptyState>
        )}
      </CardContent>
      {services.length ? <TablePagination {...pager} shown={pageRows.length} unit="service" className="md:px-4" /> : null}
    </Card>
  );
}

// ---------- Hoạt động gần đây ----------

/** Icon + tông màu theo loại sự kiện timeline — dùng chung với tab Timeline ở chi tiết incident. */
export function eventMeta(kind: string): { icon: LucideIcon; tone: Tone } {
  if (kind === "incident_opened") return { icon: SirenIcon, tone: "critical" };
  if (kind === "incident_resolved") return { icon: CircleCheckIcon, tone: "success" };
  if (kind === "alert_firing") return { icon: BellRingIcon, tone: "high" };
  if (kind === "alert_resolved") return { icon: BellOffIcon, tone: "success" };
  if (kind.startsWith("alert_")) return { icon: BellIcon, tone: "info" };
  if (kind.startsWith("rca_") || kind.startsWith("diagnosis_")) return { icon: ScanSearchIcon, tone: "primary" };
  if (kind === "proposal_rejected" || kind === "proposal_expired") return { icon: CircleXIcon, tone: "neutral" };
  if (kind.startsWith("proposal_")) return { icon: SendIcon, tone: "warning" };
  if (kind.startsWith("execution_")) return { icon: PlayIcon, tone: "progress" };
  return { icon: ActivityIcon, tone: "neutral" };
}

const hhmm = (iso: string) => {
  const d = new Date(iso);
  return `${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}`;
};

export function ActivityCard({
  items,
  now,
  rangeLabel,
  onShowAllTime,
}: {
  items: ActivityItem[];
  now: number;
  rangeLabel: string;
  /** Có khi đang lọc theo khoảng thời gian (≠ Toàn bộ): thao tác sửa cho trạng thái rỗng. */
  onShowAllTime?: () => void;
}) {
  const { pageRows, ...pager } = usePagination(items, LIST_PAGE_SIZE, rangeLabel);
  return (
    <Card className={cn("gap-3", items.length && "pb-0")}>
      <ListHeader
        title="Hoạt động gần đây"
        description={`Sự kiện mới nhất ${rangePhrase(rangeLabel)}`}
      />
      <CardContent className="flex-1">
        {items.length ? (
          // Trục thời gian: đường dọc liền qua cột chấm; cột giờ 40px + gap 8px + nửa cột chấm 12px → tâm 60px (left-15).
          <ol className="relative space-y-1 before:absolute before:top-4 before:bottom-4 before:left-15 before:w-px before:bg-border">
            {pageRows.map((it, i) => {
              const { icon: Icon } = eventMeta(it.event.kind);
              return (
                <li key={`${it.incidentId}-${it.event.at}-${pager.start + i}`} className="grid grid-cols-[2.5rem_1.5rem_minmax(0,1fr)] items-start gap-x-2">
                  <time dateTime={it.event.at} className="pt-2 font-mono text-xs text-muted-foreground tabular-nums">
                    {hhmm(it.event.at)}
                  </time>
                  <span className="relative z-10 mt-3 size-2 justify-self-center rounded-full bg-muted-foreground/40 ring-4 ring-card" aria-hidden />
                  <Link
                    href={`/incidents/${encodeURIComponent(it.incidentId)}`}
                    className="min-w-0 rounded-lg px-2 py-1 transition-colors outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring/50"
                  >
                    <p className="flex min-w-0 items-center gap-2 text-sm font-medium" title={it.event.message}>
                      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                      <span className="truncate">{it.event.message}</span>
                    </p>
                    <p className="flex min-w-0 items-center gap-x-3 truncate pl-6 text-xs text-muted-foreground">
                      <MetaItem icon={HashIcon}>
                        <span className="font-mono">{it.incidentId}</span>
                      </MetaItem>
                      <SeverityText severity={it.severity} />
                      <MetaItem icon={ClockIcon}>{relativeTime(it.event.at, now)}</MetaItem>
                    </p>
                  </Link>
                </li>
              );
            })}
          </ol>
        ) : (
          <EmptyState icon={ActivityIcon} className="py-8" action={<ShowAllTime onClick={onShowAllTime} />}>
            Chưa có hoạt động nào trong khoảng này.
          </EmptyState>
        )}
      </CardContent>
      {items.length ? <TablePagination {...pager} shown={pageRows.length} unit="sự kiện" className="md:px-4" /> : null}
    </Card>
  );
}
