"use client";

// Màn danh sách incident (MVP-11): thẻ thống kê + bộ lọc (wireframe §2.3, giữ trên URL) + bảng incident
// mới nhất trước, tự làm mới mỗi 3 giây. Badge / nhãn / định dạng giờ dùng chung (components/incident-*).
// G6-10: incident đã kết thúc có thêm badge review post-mortem dưới trạng thái. v2.39: chỉ khi đã có bản post-mortem
// (Đã ghi / Cần sửa / Đã duyệt); incident cần nhưng chưa viết thì xem ở thẻ "Cần post-mortem" và bộ lọc Post-mortem.
import { CloudOffIcon, RefreshCwIcon, SearchXIcon, ShieldCheckIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { ConfidenceBadge, ReviewStatusBadge, SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { formatDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { PageTourButton } from "@/components/page-tour-button";
import { usePageTour } from "@/components/product-tour";
import { EmptyTableRow } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import { useAuth } from "@/lib/auth";
import type { Incident, IncidentListItem, ReviewStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

import { FILTER_GRID, FilterBar, IncidentSearch } from "./filter-bar";
import { applyFilters, hasActiveFilters, serviceOptions, useFilters } from "./filters";
import { KpiCards } from "./kpi-cards";
import { useIncidents } from "./use-incidents";

/** v2.39: badge review ở danh sách chỉ khi đã có bản post-mortem. */
const LIST_REVIEW_BADGES: ReadonlySet<ReviewStatus> = new Set(["in_review", "changes_requested", "closed"]);

const COLUMNS = 8;
/** Số incident mỗi trang. */
const PAGE_SIZE = 10;

/** Service nghi phạm = root cause agent kết luận; chưa có thì là service phát alert đầu tiên. */
function suspect(inc: Incident): { name: string; confirmed: boolean } | null {
  if (inc.root_cause) return { name: inc.root_cause, confirmed: true };
  return inc.services[0] ? { name: inc.services[0], confirmed: false } : null;
}

export function IncidentList() {
  const router = useRouter();
  const { filters, setFilter, clearFilters } = useFilters();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh } = useIncidents();

  const { user } = useAuth();
  const me = user?.username ?? null;
  const rows = useMemo(() => applyFilters(data ?? [], filters, undefined, me), [data, filters, me]);
  const services = useMemo(() => serviceOptions(data ?? []), [data]);

  // Phân trang ở client, 10 incident / trang. Đổi bộ lọc → về trang 1.
  const { pageRows, ...pager } = usePagination(rows, PAGE_SIZE, JSON.stringify(filters));
  usePageTour("incidents", data !== null);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Danh sách incident"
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
            <PageTourButton tour="incidents" />
          </>
        }
      />

      {error ? (
        <ErrorBanner
          error={error}
          what="danh sách incident"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}

      <div data-tour="incidents-kpi">
        <KpiCards incidents={data} loading={loading} />
      </div>

      <Card className="gap-0 py-0">
        {/* Tiêu đề + mô tả bên trái, tìm kiếm bên phải; hàng bộ lọc ở dưới đường kẻ. */}
        <CardHeader className={cn("flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6 xl:grid has-data-[slot=card-description]:grid-rows-[auto]", FILTER_GRID)}>
          <div className="flex min-w-0 flex-col gap-(--title-gap) xl:col-span-7">
            <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
              Incident
              {data ? (
                <span className="text-sm font-normal text-muted-foreground tabular-nums">
                  {rows.length} / {data.length}
                </span>
              ) : null}
            </CardTitle>
            <CardDescription>Mỗi dòng là một incident đã gom từ nhiều alert · mới nhất trước</CardDescription>
          </div>
          <div data-tour="incidents-search" className="w-full sm:w-80 xl:w-full">
            <IncidentSearch value={filters.q} onChange={(q) => setFilter("q", q)} />
          </div>
        </CardHeader>

        <CardContent data-tour="incidents-filters" className="border-b py-4 md:px-6">
          <FilterBar filters={filters} services={services} setFilter={setFilter} clearFilters={clearFilters} />
        </CardContent>

        <Table data-tour="incidents-table">
          {/* Nền xám + chữ in hoa để tách hàng tiêu đề cột khỏi các dòng dữ liệu nền trắng. */}
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4 md:pl-6">Mã incident</TableHead>
              <TableHead>Service nghi phạm</TableHead>
              <TableHead>Mức độ</TableHead>
              <TableHead className="text-center">Số alert</TableHead>
              <TableHead>Độ tin cậy</TableHead>
              <TableHead>Trạng thái</TableHead>
              <TableHead>IC</TableHead>
              <TableHead className="pr-4 md:pr-6">Thời gian mở</TableHead>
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
                  Không có incident khớp bộ lọc.
                </EmptyTableRow>
              ) : (
                <EmptyTableRow colSpan={COLUMNS} icon={ShieldCheckIcon}>
                  Chưa có incident nào — hệ thống chưa nhận alert cần gom.
                </EmptyTableRow>
              )
            ) : (
              pageRows.map((inc) => <IncidentRow key={inc.id} inc={inc} onOpen={() => router.push(`/incidents/${inc.id}`)} />)
            )}
          </TableBody>
        </Table>

        {rows.length > 0 ? <TablePagination {...pager} shown={pageRows.length} unit="incident" /> : null}
      </Card>
    </main>
  );
}

function IncidentRow({ inc, onOpen }: { inc: IncidentListItem; onOpen: () => void }) {
  const s = suspect(inc);
  const summary = incidentSummary(inc);
  const others = inc.services.filter((name) => name !== s?.name);
  return (
    <TableRow className="cursor-pointer" onClick={onOpen}>
      <TableCell className="py-3 pl-4 md:pl-6">
        <Link
          href={`/incidents/${inc.id}`}
          onClick={(e) => e.stopPropagation()}
          // Mã incident luôn chữ đen (màu chữ chính), không đổi theo màu chủ đạo.
          className="font-mono text-sm font-medium text-foreground no-underline hover:underline"
        >
          {inc.id}
        </Link>
        {summary ? <div className="max-w-56 truncate text-xs text-muted-foreground">{summary}</div> : null}
      </TableCell>
      <TableCell>
        {s ? (
          <>
            <Badge variant="secondary" className="font-mono">
              {s.name}
            </Badge>
            {!s.confirmed ? <span className="ml-1 text-xs text-muted-foreground">(chưa có RCA)</span> : null}
            {others.length ? (
              <div className="mt-1 max-w-56 truncate text-xs text-muted-foreground">Ảnh hưởng: {others.join(", ")}</div>
            ) : null}
          </>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>
        <SeverityBadge severity={inc.severity} />
      </TableCell>
      {/* Chỉ số lượng: alert_ids là id nội bộ (uuid), không có ích cho người xem; tên alert xem ở trang incident. */}
      <TableCell className="text-center font-medium tabular-nums">{inc.alert_ids.length}</TableCell>
      <TableCell>
        {inc.confidence ? (
          <ConfidenceBadge confidence={inc.confidence} />
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>
        <div className="flex flex-col items-start gap-1">
          <StatusBadge status={inc.status} needsHuman={needsHumanAction(inc)} />
          {inc.review_status && LIST_REVIEW_BADGES.has(inc.review_status) ? <ReviewStatusBadge status={inc.review_status} /> : null}
        </div>
      </TableCell>
      <TableCell className="whitespace-nowrap">
        {inc.commander ? (
          <span className="font-mono text-sm">{inc.commander}</span>
        ) : inc.status === "resolved" ? (
          <span className="text-muted-foreground">—</span>
        ) : (
          <span className="text-xs font-medium text-warning">Chưa nhận</span>
        )}
      </TableCell>
      <TableCell className="pr-4 whitespace-nowrap tabular-nums md:pr-6">{formatDateTime(inc.opened_at)}</TableCell>
    </TableRow>
  );
}
