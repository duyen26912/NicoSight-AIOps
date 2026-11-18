"use client";

// Màn danh sách incident (MVP-11): thẻ thống kê + bộ lọc (wireframe §2.3, giữ trên URL) + bảng incident
// mới nhất trước, tự làm mới mỗi 3 giây. Badge / nhãn / định dạng giờ dùng chung (components/incident-*).
import { AlertTriangleIcon, ChevronLeftIcon, ChevronRightIcon, RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { CONFIDENCE_CLASS, CONFIDENCE_LABEL, formatClock, formatDateTime, incidentSummary } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { USE_MOCKS } from "@/lib/auth";
import type { Incident } from "@/lib/types";
import { cn } from "@/lib/utils";

import { FILTER_GRID, FilterBar, IncidentSearch } from "./filter-bar";
import { applyFilters, hasActiveFilters, serviceOptions, useFilters } from "./filters";
import { KpiCards } from "./kpi-cards";
import { LIST_POLL_MS, useIncidents } from "./use-incidents";

const COLUMNS = 7;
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
  const { data, error, loading, updatedAt, refresh } = useIncidents();

  const rows = useMemo(() => applyFilters(data ?? [], filters), [data, filters]);
  const services = useMemo(() => serviceOptions(data ?? []), [data]);

  // Phân trang ở client, 10 incident / trang. Đổi bộ lọc → về trang 1 (đặt lại lúc render, không qua effect).
  const filterKey = JSON.stringify(filters);
  const [pageState, setPageState] = useState({ key: filterKey, page: 1 });
  if (pageState.key !== filterKey) setPageState({ key: filterKey, page: 1 });
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const page = Math.min(pageState.page, pageCount); // dữ liệu poll về ít đi thì không đứng ở trang rỗng
  const pageRows = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const goTo = (p: number) => setPageState({ key: filterKey, page: Math.min(Math.max(p, 1), pageCount) });

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Danh sách incident"
        description={
          <>
            Tự làm mới mỗi {LIST_POLL_MS / 1000} giây
            {updatedAt ? ` · cập nhật lúc ${formatClock(updatedAt)}` : ""}
            {USE_MOCKS ? " · dữ liệu mock" : ""}
          </>
        }
        actions={
          <Button variant="outline" size="lg" className="bg-card" onClick={refresh}>
            <RefreshCwIcon aria-hidden />
            Làm mới
          </Button>
        }
      />

      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive"
        >
          <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            Không tải được danh sách: {error.message}
            {data ? " — đang hiển thị dữ liệu lần tải trước." : ""}
          </span>
        </div>
      ) : null}

      <KpiCards incidents={data} />

      <Card className="gap-0 py-0">
        {/* Tiêu đề + mô tả bên trái, tìm kiếm bên phải; hàng bộ lọc ở dưới đường kẻ. */}
        <CardHeader className={cn("flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6 lg:grid", FILTER_GRID)}>
          <div className="flex min-w-0 flex-col gap-1 lg:col-span-4">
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
          <div className="w-full sm:w-80 lg:w-full">
            <IncidentSearch value={filters.q} onChange={(q) => setFilter("q", q)} />
          </div>
        </CardHeader>

        <CardContent className="border-b py-4 md:px-6">
          <FilterBar filters={filters} services={services} setFilter={setFilter} clearFilters={clearFilters} />
        </CardContent>

        <Table>
          {/* Nền xám + chữ in hoa để tách hàng tiêu đề cột khỏi các dòng dữ liệu nền trắng. */}
          <TableHeader className="bg-muted/60 [&_th]:h-11 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4 md:pl-6">Incident</TableHead>
              <TableHead>Service nghi phạm</TableHead>
              <TableHead>Severity</TableHead>
              <TableHead className="text-center">Số alert</TableHead>
              <TableHead>Confidence</TableHead>
              <TableHead>Trạng thái</TableHead>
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
              <TableRow>
                <TableCell colSpan={COLUMNS} className="py-10 text-center text-muted-foreground">
                  {data === null ? (
                    "Chưa có dữ liệu."
                  ) : hasActiveFilters(filters) ? (
                    <>
                      Không có incident khớp bộ lọc.{" "}
                      <Button variant="link" size="sm" className="h-auto p-0" onClick={clearFilters}>
                        Xoá bộ lọc
                      </Button>
                    </>
                  ) : (
                    "Chưa có incident nào."
                  )}
                </TableCell>
              </TableRow>
            ) : (
              pageRows.map((inc) => <IncidentRow key={inc.id} inc={inc} onOpen={() => router.push(`/incidents/${inc.id}`)} />)
            )}
          </TableBody>
        </Table>

        {rows.length > 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 py-4 text-sm text-muted-foreground md:px-6">
            <span className="tabular-nums">
              Hiển thị {(page - 1) * PAGE_SIZE + 1}–{(page - 1) * PAGE_SIZE + pageRows.length} trong {rows.length} incident
            </span>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="icon-sm" onClick={() => goTo(page - 1)} disabled={page <= 1} aria-label="Trang trước">
                <ChevronLeftIcon />
              </Button>
              <span className="tabular-nums">
                Trang {page} / {pageCount}
              </span>
              <Button
                variant="outline"
                size="icon-sm"
                onClick={() => goTo(page + 1)}
                disabled={page >= pageCount}
                aria-label="Trang sau"
              >
                <ChevronRightIcon />
              </Button>
            </div>
          </div>
        ) : null}
      </Card>
    </main>
  );
}

function IncidentRow({ inc, onOpen }: { inc: Incident; onOpen: () => void }) {
  const s = suspect(inc);
  const summary = incidentSummary(inc);
  const others = inc.services.filter((name) => name !== s?.name);
  return (
    <TableRow className="cursor-pointer" onClick={onOpen}>
      <TableCell className="py-3 pl-4 md:pl-6">
        <Link
          href={`/incidents/${inc.id}`}
          onClick={(e) => e.stopPropagation()}
          className="font-mono text-sm font-medium underline-offset-4 hover:underline"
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
      <TableCell className="text-center">
        <Tooltip>
          <TooltipTrigger
            onClick={(e) => e.stopPropagation()}
            className="rounded px-1.5 font-medium tabular-nums underline decoration-dotted underline-offset-4"
          >
            {inc.alert_ids.length}
          </TooltipTrigger>
          <TooltipContent>{inc.alert_ids.length ? inc.alert_ids.join(", ") : "Không có alert"}</TooltipContent>
        </Tooltip>
      </TableCell>
      <TableCell>
        {inc.confidence ? (
          <Badge variant="outline" className={CONFIDENCE_CLASS[inc.confidence]}>
            {CONFIDENCE_LABEL[inc.confidence]}
          </Badge>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>
        <StatusBadge status={inc.status} />
      </TableCell>
      <TableCell className="pr-4 whitespace-nowrap tabular-nums md:pr-6">{formatDateTime(inc.opened_at)}</TableCell>
    </TableRow>
  );
}
