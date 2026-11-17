"use client";

// Màn danh sách incident (MVP-11): thẻ thống kê + bảng incident mới nhất trước, lọc theo trạng thái
// (giữ trên URL ?status=), tự làm mới mỗi 3 giây. Badge / nhãn / định dạng giờ dùng chung với màn chi tiết (MVP-12, ./[id]/).
import { RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { USE_MOCKS } from "@/lib/auth";
import type { Confidence, Incident, IncidentStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SeverityBadge, StatusBadge } from "./[id]/badges";
import { CONFIDENCE_LABEL, formatClock, formatDateTime, incidentSummary, STATUS_LABEL } from "./[id]/display";
import { FilterBar } from "./filter-bar";
import { applyBaseFilters, hasActiveFilters, serviceOptions, STATUS_ORDER, useFilters } from "./filters";
import { KpiCards } from "./kpi-cards";
import { LIST_POLL_MS, useIncidents } from "./use-incidents";

const COLUMNS = 7;

/** Màu confidence theo "Quy ước giao diện": xanh lá = chắc chắn · vàng = trung bình · viền đứt = không chắc. */
const CONFIDENCE_CLASS: Record<Confidence, string> = {
  high: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  medium: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200",
  uncertain: "border-dashed border-amber-400 text-amber-800 dark:border-amber-600 dark:text-amber-200",
};

/** Service nghi phạm = root cause agent kết luận; chưa có thì là service phát alert đầu tiên. */
function suspect(inc: Incident): { name: string; confirmed: boolean } | null {
  if (inc.root_cause) return { name: inc.root_cause, confirmed: true };
  return inc.services[0] ? { name: inc.services[0], confirmed: false } : null;
}

export function IncidentList() {
  const router = useRouter();
  const { filters, setFilter, clearFilters } = useFilters();
  const filter = filters.status;
  const { data, error, loading, updatedAt, refresh } = useIncidents();

  // Lọc mọi thứ trừ trạng thái trước, để số trên nút trạng thái khớp với tìm kiếm / mức độ / service / thời gian.
  const base = useMemo(() => applyBaseFilters(data ?? [], filters), [data, filters]);
  const services = useMemo(() => serviceOptions(data ?? []), [data]);

  const counts = useMemo(() => {
    const c = Object.fromEntries(STATUS_ORDER.map((s) => [s, 0])) as Record<IncidentStatus, number>;
    for (const inc of base) c[inc.status] += 1;
    return c;
  }, [base]);

  const rows = useMemo(() => base.filter((inc) => !filter || inc.status === filter), [base, filter]);
  const setStatus = (status: IncidentStatus | null) => setFilter("status", status);

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Danh sách incident</h1>
          <p className="text-sm text-muted-foreground">
            Tự làm mới mỗi {LIST_POLL_MS / 1000} giây
            {updatedAt ? ` · cập nhật lúc ${formatClock(updatedAt)}` : ""}
            {USE_MOCKS ? " · dữ liệu mock" : ""}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refresh}>
          <RefreshCwIcon />
          Làm mới
        </Button>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"
        >
          Không tải được danh sách: {error.message}
          {data ? " — đang hiển thị dữ liệu lần tải trước." : ""}
        </div>
      ) : null}

      <KpiCards incidents={data} />

      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">Incident</CardTitle>
          <CardDescription>Mỗi dòng là một incident đã gom từ nhiều alert · mới nhất trước</CardDescription>
          <CardAction className="text-sm text-muted-foreground tabular-nums">
            {data ? `${rows.length} / ${data.length}` : null}
          </CardAction>
        </CardHeader>

        <CardContent className="flex flex-col gap-3">
          <FilterBar filters={filters} services={services} setFilter={setFilter} clearFilters={clearFilters} />
          <div role="group" aria-label="Lọc theo trạng thái" className="flex flex-wrap gap-1.5">
            <FilterChip active={!filter} onClick={() => setStatus(null)} label="Tất cả" count={base.length} />
            {STATUS_ORDER.map((s) => (
              <FilterChip
                key={s}
                active={filter === s}
                onClick={() => setStatus(filter === s ? null : s)}
                label={STATUS_LABEL[s]}
                count={counts[s]}
              />
            ))}
          </div>
        </CardContent>

        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="pl-4">Incident</TableHead>
              <TableHead>Service nghi phạm</TableHead>
              <TableHead>Severity</TableHead>
              <TableHead className="text-center">Số alert</TableHead>
              <TableHead>Confidence</TableHead>
              <TableHead>Trạng thái</TableHead>
              <TableHead className="pr-4">Thời gian mở</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && !data ? (
              Array.from({ length: 4 }, (_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: COLUMNS }, (_, j) => (
                    <TableCell key={j} className="first:pl-4 last:pr-4">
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
              rows.map((inc) => <IncidentRow key={inc.id} inc={inc} onOpen={() => router.push(`/incidents/${inc.id}`)} />)
            )}
          </TableBody>
        </Table>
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
      <TableCell className="pl-4">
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
      <TableCell className="pr-4 whitespace-nowrap tabular-nums">{formatDateTime(inc.opened_at)}</TableCell>
    </TableRow>
  );
}

function FilterChip({
  active,
  onClick,
  label,
  count,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  count: number;
}) {
  return (
    <Button
      variant={active ? "default" : "outline"}
      size="sm"
      aria-pressed={active}
      onClick={onClick}
      className={cn(!active && count === 0 && "text-muted-foreground")}
    >
      {label}
      <span className={cn("tabular-nums", active ? "opacity-80" : "text-muted-foreground")}>{count}</span>
    </Button>
  );
}
