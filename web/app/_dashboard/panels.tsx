// Các khối của Tổng quan: "Đề xuất chờ phê duyệt" (Team Lead), "Post-mortem cần review" (Team Lead, G6-10), bảng service
// bị ảnh hưởng, dòng thời gian hoạt động.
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
  ClipboardCheckIcon,
  ClipboardListIcon,
  ClockIcon,
  HashIcon,
  EyeIcon,
  PlayIcon,
  ScanSearchIcon,
  SendIcon,
  SirenIcon,
  TimerIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { SeverityBadge, SeverityText } from "@/components/incident-badges";
import { countdown, describeAction, formatDateTime, incidentSummary, relativeTime, SEVERITY_FULL } from "@/components/incident-display";
import type { Tone } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { MetaItem } from "@/components/update-status";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Incident, IncidentDetail, Proposal, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

import { postMortemHref } from "@/app/incidents/[id]/detail-view";
import { useNow } from "@/app/incidents/[id]/hooks";

import { rangePhrase, SEVERITY_RANK, type ActivityItem, type ServiceStat } from "./data";
import type { ReviewQueueItem } from "./metrics";

/** Nút Duyệt: nền xanh lá, chữ và icon trắng, hover đậm hơn. */
const APPROVE = "bg-approve text-white hover:bg-approve-hover";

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
      <div className="row-span-2 flex min-w-0 flex-col gap-(--title-gap)">
        <CardTitle className="text-base font-semibold">{title}</CardTitle>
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

// ---------- Đề xuất chờ phê duyệt (Team Lead) ----------

/** Đồng hồ hạn duyệt: vàng khi còn < 5 phút, xám "Đã hết hạn" khi quá hạn. */
function Deadline({ expiresAt, nowMs }: { expiresAt: number | null; nowMs: number }) {
  if (expiresAt === null) return null;
  const left = countdown(new Date(expiresAt).toISOString(), nowMs);
  const soon = left !== null && expiresAt - nowMs < 5 * 60_000;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap tabular-nums",
        !left ? "text-muted-foreground" : soon ? "font-medium text-warning" : "text-foreground",
      )}
      title="Hạn duyệt (15 phút kể từ khi gửi)"
    >
      <TimerIcon className="size-3.5 shrink-0" aria-hidden />
      {left ? (
        <>
          Còn <span className="font-mono">{left}</span>
        </>
      ) : (
        "Đã hết hạn"
      )}
    </span>
  );
}

export interface ApprovalRow {
  inc: Incident;
  proposal: Proposal | null;
  expiresAt: number | null;
}

/** Mỗi đề xuất `pending` một dòng; incident chưa tải được chi tiết vẫn có một dòng (chưa biết đề xuất nào). */
export function approvalRows(items: Incident[], details: Record<string, IncidentDetail>): ApprovalRow[] {
  return items
    .flatMap((inc): ApprovalRow[] => {
      const pending = (details[inc.id]?.proposals ?? []).filter((p) => p.status === "pending");
      if (!pending.length) return [{ inc, proposal: null, expiresAt: null }];
      return pending.map((p) => {
        const t = p.expires_at ? Date.parse(p.expires_at) : NaN;
        return { inc, proposal: p, expiresAt: Number.isFinite(t) ? t : null };
      });
    })
    .sort((a, b) => (a.expiresAt ?? Infinity) - (b.expiresAt ?? Infinity));
}

/**
 * "Đề xuất Team Lead duyệt" (Team Lead, hàng 3 Tổng quan, cùng vị trí với "Công việc cần xử lý" của SRE).
 * Mỗi dòng: incident liên quan, mã đề xuất, người gửi, thời gian đã chờ, hạn duyệt; gần hết hạn lên đầu.
 * Xem / Duyệt mở trang incident (HITL: hộp thoại duyệt có dry-run, rollback ở đó). Quá hạn thì Duyệt khoá.
 */
export function ProposalApprovalsCard({
  items,
  details = {},
  ready = true,
}: {
  items: Incident[];
  details?: Record<string, IncidentDetail>;
  /** Đã tải xong chi tiết các incident chờ duyệt (để biết đề xuất nào đang pending). */
  ready?: boolean;
}) {
  const nowMs = useNow();
  const rows = approvalRows(items, details);
  const known = rows.filter((r) => r.proposal).length;
  const count = ready ? known || rows.length : null;
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <div className="row-span-2 flex min-w-0 flex-col gap-(--title-gap)">
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            Đề xuất Team Lead duyệt
            <Badge variant="secondary" className="h-5 min-w-5 px-1.5 text-xs tabular-nums" aria-label={`${count ?? "…"} đề xuất đang chờ`}>
              {count ?? "…"}
            </Badge>
          </CardTitle>
          <CardDescription>Các đề xuất do SRE gửi lên</CardDescription>
        </div>
        {/* "Xem tất cả" ở góc trên phải, ngang tiêu đề, giống Service bị ảnh hưởng / Hoạt động gần đây. */}
        <CardAction>
          <ViewAll href="/approvals" />
        </CardAction>
      </CardHeader>
      {/* flex-1: phần thân chiếm hết chiều cao còn lại của card để trạng thái rỗng nằm giữa. */}
      <CardContent className="flex flex-1 flex-col px-0">
        {rows.length ? (
          <ul className="divide-y">
            {rows.map(({ inc, proposal: p, expiresAt }) => {
              const href = `/incidents/${encodeURIComponent(inc.id)}`;
              const expired = expiresAt !== null && expiresAt <= nowMs;
              // Tính từ lúc gửi duyệt thật; useNow chạy lại theo thời gian nên chữ tự cập nhật.
              const sentAgo = p?.submitted_at ? relativeTime(p.submitted_at, nowMs) : null;
              return (
                <li key={p?.id ?? inc.id} className="@container space-y-2 px-4 py-3 text-sm">
                  {/* Một hàng: mức độ → hành động đề xuất → mã incident → thời gian gửi → Xem chi tiết → Duyệt. Card hẹp thì xuống dòng. */}
                  <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 @xl:flex-nowrap">
                    <SeverityBadge severity={inc.severity} tone="soft" />
                    {/* Hành động đề xuất là chữ nổi bật nhất; chưa có đề xuất thì hiện tên sự cố ở chỗ này. */}
                    <p className="min-w-0 truncate font-semibold text-foreground" title={p ? describeAction(p) : undefined}>
                      {p ? describeAction(p) : (incidentSummary(inc) ?? inc.id)}
                    </p>
                    <span className="shrink-0 font-mono text-xs text-muted-foreground" title="Mã incident">
                      {inc.id}
                    </span>
                    {sentAgo ? (
                      <span className="shrink-0 text-xs whitespace-nowrap text-muted-foreground tabular-nums" title={`Gửi lúc ${formatDateTime(p?.submitted_at)}`}>
                        {sentAgo}
                      </span>
                    ) : null}
                    <div className="ml-auto flex shrink-0 gap-2">
                      <Link href={href} className={cn(buttonVariants({ variant: "outline", size: "sm" }), "bg-card")}>
                        <EyeIcon aria-hidden />
                        Xem chi tiết
                      </Link>
                      {expired ? (
                        <Button size="sm" className={cn("px-3", APPROVE)} disabled title="Đề xuất đã hết hạn, SRE cần gửi duyệt lại">
                          <CheckIcon aria-hidden />
                          Duyệt
                        </Button>
                      ) : (
                        <Link href={`${href}#quyet-dinh`} className={cn(buttonVariants({ size: "sm" }), "px-3", APPROVE)}>
                          <CheckIcon aria-hidden />
                          Duyệt
                        </Link>
                      )}
                    </div>
                  </div>
                  {!p && !ready ? <p className="text-xs text-muted-foreground">Đang tải đề xuất…</p> : null}
                  {p || expiresAt !== null ? (
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
                      {p ? <span>{incidentSummary(inc) ?? inc.id}</span> : null}
                      {p ? (
                        <span className="font-mono" title="Mã đề xuất">
                          {p.id}
                        </span>
                      ) : null}
                      {p?.requester ? (
                        <MetaItem icon={SendIcon}>
                          <span className="font-mono">{p.requester}</span> gửi
                        </MetaItem>
                      ) : null}
                      <Deadline expiresAt={expiresAt} nowMs={nowMs} />
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <EmptyState icon={CircleCheckIcon} className="flex-1 py-8">
            Không có đề xuất nào đang chờ duyệt.
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

// ---------- Post-mortem cần review (Team Lead, G6-10) ----------

/**
 * Hàng "Cần review" của Team Lead: post-mortem SRE đã lưu, chờ đóng / trả lại; chờ lâu nhất lên đầu. Không đặt ở trang
 * /approvals (chỉ dành cho đề xuất HITL). Mỗi dòng mở thẳng tab Post-mortem của incident (nút review nằm ở đó).
 */
export function PostMortemReviewCard({ items, now }: { items: ReviewQueueItem[]; now: number }) {
  const { pageRows, ...pager } = usePagination(items, LIST_PAGE_SIZE, "review");
  return (
    <Card className={cn("gap-0 py-0", items.length && "pb-0")}>
      <CardHeader className="border-b py-4">
        <div className="row-span-2 flex min-w-0 flex-col gap-(--title-gap)">
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            Post-mortem cần review
            <Badge variant="secondary" className="h-5 min-w-5 px-1.5 text-xs tabular-nums" aria-label={`${items.length} post-mortem chờ review`}>
              {items.length}
            </Badge>
          </CardTitle>
          <CardDescription>SRE đã lưu, chờ Team Lead đóng hoặc trả lại</CardDescription>
        </div>
        <CardAction>
          <ViewAll href="/incidents?review=in_review" />
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col px-0">
        {items.length ? (
          <ul className="divide-y">
            {pageRows.map(({ inc, since }) => (
              <li key={inc.id} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 text-sm">
                <SeverityBadge severity={inc.severity} tone="soft" />
                <p className="min-w-0 flex-1 truncate font-semibold text-foreground" title={incidentSummary(inc) ?? inc.id}>
                  {incidentSummary(inc) ?? inc.id}
                </p>
                <span className="shrink-0 font-mono text-xs text-muted-foreground" title="Mã incident">
                  {inc.id}
                </span>
                {since !== null ? (
                  <MetaItem icon={ClockIcon}>
                    <span className="whitespace-nowrap tabular-nums" title={`Chờ từ ${formatDateTime(new Date(since).toISOString())}`}>
                      {relativeTime(new Date(since).toISOString(), now)}
                    </span>
                  </MetaItem>
                ) : null}
                <Link href={postMortemHref(inc.id)} className={cn(buttonVariants({ variant: "outline", size: "sm" }), "ml-auto bg-card")}>
                  <ClipboardCheckIcon aria-hidden />
                  Review
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState icon={CircleCheckIcon} className="flex-1 py-8">
            Không có post-mortem nào chờ review.
          </EmptyState>
        )}
      </CardContent>
      {items.length ? <TablePagination {...pager} shown={pageRows.length} unit="post-mortem" className="md:px-4" /> : null}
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
                <TableHead className="text-center text-xs text-muted-foreground" title="Số incident service này là nguyên nhân gốc">
                  Gây lỗi
                </TableHead>
                <TableHead className="text-center text-xs text-muted-foreground" title="Số incident service này chỉ bị lan sang">
                  Bị ảnh hưởng
                </TableHead>
                <TableHead className="pr-3 text-left text-xs text-muted-foreground">Mức độ ảnh hưởng</TableHead>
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
                      {/* Tên service giữ chữ đen ở mọi màu chủ đạo. */}
                      <Link
                        href={`/incidents?service=${encodeURIComponent(s.service)}`}
                        className="flex min-w-0 items-center gap-2.5 font-medium text-foreground underline-offset-4 hover:underline"
                        title={s.service}
                      >
                        <BoxIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                        <span className="truncate text-sm">{s.service}</span>
                      </Link>
                    </TableCell>
                    <TableCell className={cn("text-center tabular-nums", s.asRoot ? "font-medium text-critical" : "text-muted-foreground")}>
                      {s.asRoot}
                    </TableCell>
                    <TableCell className="text-center tabular-nums">{s.asAffected}</TableCell>
                    <TableCell className="pr-3 text-left">
                      {/* Badge vừa khít nội dung, căn trái ô: mọi badge bắt đầu cùng một vị trí ngang. */}
                      <SeverityBadge
                        severity={imp.severity}
                        tone="soft"
                        title={`${imp.count} incident mức ${SEVERITY_FULL[imp.severity]}`}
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
  if (kind === "postmortem_saved") return { icon: ClipboardListIcon, tone: "neutral" };
  if (kind.startsWith("review_")) return { icon: ClipboardCheckIcon, tone: "primary" };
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
                      {/* Cột mức độ rộng cố định (vừa "SEV0") để đồng hồ + thời gian thẳng một trục dọc ở mọi dòng. */}
                      <SeverityText severity={it.severity} className="w-16 shrink-0" />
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
