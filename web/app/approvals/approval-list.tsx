"use client";

// Trang Phê duyệt (G5-41): 3 tab theo quyết định + tìm kiếm / bộ lọc + bảng đề xuất, cùng cấu trúc với danh sách incident.
// Bảng chỉ để theo dõi: duyệt / từ chối làm ở trang chi tiết incident, nơi có bằng chứng, dry-run và rollback.
import { CloudOffIcon, InboxIcon, RefreshCwIcon, SearchXIcon, ServerIcon, SquareArrowOutUpRightIcon, TriangleAlertIcon, UserRoundIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { AUDIT_FILTER_GRID } from "@/app/audit/audit-filter-bar";
import { IncidentSearch } from "@/app/incidents/filter-bar";
import { useNow } from "@/app/incidents/[id]/hooks";
import { CopyIdButton } from "@/components/copy-id-button";
import { SeverityBadge } from "@/components/incident-badges";
import { actionSentence, describeAction, formatDateTime, relativeTime } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { PageTourButton } from "@/components/page-tour-button";
import { usePageTour } from "@/components/product-tour";
import { EmptyTableRow } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import { blastSummary } from "@/lib/blast";
import { cn } from "@/lib/utils";

import { PROPOSALS_LIMIT } from "./approvals-api";
import { DecisionBadge, ImpactBadge } from "./badges";
import {
  applyFilters,
  approvalRows,
  countByTab,
  hasActiveFilters,
  PAGE_SIZE,
  senderOptions,
  serviceOptions,
  TAB_LABEL,
  TABS,
  type ApprovalRow,
  type ApprovalTab,
} from "./data";
import { ApprovalFilterBar } from "./filter-bar";
import { useApprovalFilters } from "./use-approval-filters";
import { useApprovals } from "./use-approvals";

const COLUMNS = 9;

const EMPTY_TAB: Record<ApprovalTab, string> = {
  pending: "Không có đề xuất nào đang chờ phê duyệt.",
  approved: "Chưa có đề xuất nào được phê duyệt.",
  rejected: "Chưa có đề xuất nào bị từ chối.",
};

export function ApprovalList() {
  const { filters, tab, setFilter, setTab, clearFilters } = useApprovalFilters();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh } = useApprovals();
  const nowMs = useNow(30_000);
  const router = useRouter();

  const all = useMemo(() => approvalRows(data?.proposals ?? [], data?.incidents ?? []), [data]);
  // Số trên tab theo bộ lọc đang áp dụng (trừ Trạng thái, vốn gắn với tab) để thấy kết quả nằm ở tab nào.
  const counts = useMemo(() => countByTab(applyFilters(all, { ...filters, status: null })), [all, filters]);
  const rows = useMemo(() => applyFilters(all, filters).filter((r) => r.tab === tab), [all, filters, tab]);
  const services = useMemo(() => serviceOptions(all), [all]);
  const senders = useMemo(() => senderOptions(all), [all]);

  // Đổi tab hoặc bộ lọc → về trang 1.
  const { pageRows, ...pager } = usePagination(rows, PAGE_SIZE, JSON.stringify([filters, tab]));
  usePageTour("approvals", data !== null);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Phê duyệt"
        description={
          <MetaLine>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
          </MetaLine>
        }
        actions={
          <>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh}>
              <RefreshCwIcon aria-hidden />
              Làm mới
            </Button>
            <PageTourButton tour="approvals" />
          </>
        }
      />

      {error ? (
        <ErrorBanner
          error={error}
          what="danh sách đề xuất"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}

      {data?.truncated ? (
        <p role="status" className="flex items-start gap-2 text-sm text-warning">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>Chỉ hiện {PROPOSALS_LIMIT.toLocaleString("vi-VN")} đề xuất gửi gần nhất, đề xuất cũ hơn không có ở đây.</span>
        </p>
      ) : null}

      <Card className="gap-0 py-0">
        {/* Cùng lưới cột với hàng bộ lọc (5 ô lọc như Audit): mép trái ô tìm kiếm thẳng với dấu ✕. */}
        <div className={cn("flex flex-wrap items-center justify-between gap-3 border-b px-4 py-4 md:px-6 xl:grid", AUDIT_FILTER_GRID)}>
          <Tabs data-tour="approvals-tabs" className="min-w-0 xl:col-span-6" value={tab} onValueChange={(v) => setTab(v as ApprovalTab)}>
            <TabsList className="max-w-full flex-wrap justify-start group-data-horizontal/tabs:h-auto">
              {TABS.map((t) => (
                <TabsTrigger key={t} value={t} className="h-8 flex-none px-3">
                  {TAB_LABEL[t]}
                  <Badge variant="secondary" className="h-5 min-w-5 bg-card px-1.5 text-xs text-foreground tabular-nums">
                    {data ? counts[t] : "…"}
                  </Badge>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          <div className="w-full sm:w-80 xl:w-full">
            <IncidentSearch
              value={filters.q}
              onChange={(q) => setFilter("q", q)}
              ariaLabel="Tìm đề xuất"
              placeholder="Tìm theo Incident, Service..."
            />
          </div>
        </div>

        <CardContent data-tour="approvals-filters" className="border-b py-4 md:px-6">
          <ApprovalFilterBar filters={filters} services={services} senders={senders} setFilter={setFilter} clearFilters={clearFilters} />
        </CardContent>

        {/* Màn hẹp (tablet): bảng giữ độ rộng tối thiểu và cuộn ngang, không bóp cột; cột Thao tác ghim bên phải. */}
        <Table data-tour="approvals-table" className="min-w-[69.5rem] table-fixed">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-44 pl-4 md:pl-6">Incident</TableHead>
              <TableHead className="w-[12%]">Service</TableHead>
              <TableHead className="min-[1500px]:w-[17%]">Đề xuất khắc phục</TableHead>
              <TableHead className="w-20">Mức độ</TableHead>
              <TableHead className="w-28">Tác động</TableHead>
              <TableHead className="w-34 min-[1500px]:w-auto">Trạng thái</TableHead>
              <TableHead className="w-24">Người gửi</TableHead>
              <TableHead className="w-32">Thời gian gửi</TableHead>
              <TableHead className="w-24 text-center sm:max-2xl:sticky sm:max-2xl:right-0 sm:max-2xl:bg-muted">Thao tác</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && !data ? (
              Array.from({ length: 4 }, (_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: COLUMNS }, (_, j) => (
                    <TableCell key={j} className="first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6">
                      <Skeleton className="h-5 w-full max-w-32" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : rows.length === 0 ? (
              data === null ? (
                <EmptyTableRow colSpan={COLUMNS} icon={CloudOffIcon}>
                  Chưa tải được dữ liệu — xem thông báo lỗi phía trên.
                </EmptyTableRow>
              ) : hasActiveFilters(filters) ? (
                <EmptyTableRow
                  colSpan={COLUMNS}
                  icon={SearchXIcon}
                  action={
                    <Button variant="outline" size="sm" onClick={clearFilters}>
                      Xoá bộ lọc
                    </Button>
                  }
                >
                  Không có đề xuất khớp bộ lọc.
                </EmptyTableRow>
              ) : (
                <EmptyTableRow colSpan={COLUMNS} icon={InboxIcon}>
                  {EMPTY_TAB[tab]}
                </EmptyTableRow>
              )
            ) : (
              pageRows.map((row) => (
                <Row
                  key={row.proposal.id}
                  row={row}
                  nowMs={nowMs}
                  onOpen={() => router.push(`/incidents/${encodeURIComponent(row.proposal.incident_id)}`)}
                />
              ))
            )}
          </TableBody>
        </Table>

        {rows.length > 0 ? <TablePagination {...pager} shown={pageRows.length} unit="đề xuất" /> : null}
      </Card>
    </main>
  );
}

const Dash = ({ title }: { title: string }) => (
  <span className="text-muted-foreground" title={title}>
    —
  </span>
);

function Row({ row, nowMs, onOpen }: { row: ApprovalRow; nowMs: number; onOpen: () => void }) {
  const { proposal: p } = row;
  const href = `/incidents/${encodeURIComponent(p.incident_id)}`;
  // Bấm bất kỳ đâu trên dòng đều mở incident; link và nút sao chép tự xử lý, không kích hoạt dòng.
  return (
    <TableRow className="cursor-pointer" onClick={onOpen}>
      <TableCell className="py-3 pl-4 md:pl-6">
        <div className="flex items-center gap-1">
          <Link
            href={href}
            onClick={(e) => e.stopPropagation()}
            title={p.incident_id}
            // Mã incident luôn chữ đen như ở danh sách incident.
            className="min-w-0 truncate font-mono text-[13px] font-medium text-foreground no-underline hover:underline"
          >
            {p.incident_id}
          </Link>
          <span className="flex" onClick={(e) => e.stopPropagation()}>
            <CopyIdButton value={p.incident_id} />
          </span>
        </div>
      </TableCell>
      <TableCell>
        <span className="flex min-w-0 items-center gap-1.5" title={p.target}>
          <ServerIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          <span className="truncate font-mono text-sm">{p.target}</span>
        </span>
      </TableCell>
      <TableCell className="whitespace-normal">
        {/* Tối đa 2 dòng; câu lệnh kubectl đầy đủ nằm ở tooltip. */}
        <p className="line-clamp-2 font-medium wrap-break-word text-foreground" title={`${actionSentence(p)} (${describeAction(p)})`}>
          {actionSentence(p)}
        </p>
      </TableCell>
      <TableCell>
        {row.severity ? <SeverityBadge severity={row.severity} /> : <Dash title="Không tìm thấy incident" />}
      </TableCell>
      <TableCell>
        <ImpactBadge
          impact={row.impact}
          title={p.blast_radius ? blastSummary(p.blast_radius) : "Đề xuất không có dữ liệu phạm vi ảnh hưởng"}
        />
      </TableCell>
      <TableCell>
        <DecisionBadge tab={row.tab} status={row.status} />
      </TableCell>
      <TableCell>
        {row.sender ? (
          <span className="flex min-w-0 items-center gap-1.5" title={row.sender}>
            <UserRoundIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
            <span className="truncate">{row.sender}</span>
          </span>
        ) : (
          <Dash title="Không rõ người gửi" />
        )}
      </TableCell>
      <TableCell className="tabular-nums" title={p.submitted_at ? formatDateTime(p.submitted_at) : undefined}>
        {relativeTime(p.submitted_at, nowMs)}
      </TableCell>
      <TableCell className="text-center sm:max-2xl:sticky sm:max-2xl:right-0 sm:max-2xl:bg-card">
        <Link
          href={href}
          onClick={(e) => e.stopPropagation()}
          aria-label={`Xem Incident ${p.incident_id}`}
          title="Xem Incident"
          className={cn(buttonVariants({ variant: "ghost", size: "icon-sm" }), "text-primary hover:text-primary")}
        >
          <SquareArrowOutUpRightIcon aria-hidden />
        </Link>
      </TableCell>
    </TableRow>
  );
}
