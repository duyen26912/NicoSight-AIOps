"use client";

// Màn danh sách incident (MVP-11): bảng incident mới nhất trước, lọc theo trạng thái (giữ trên URL ?status=),
// tự làm mới mỗi 3 giây. Badge / nhãn / định dạng giờ dùng chung với màn chi tiết (MVP-12, ./[id]/).
import { RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { USE_MOCKS } from "@/lib/auth";
import type { Incident, IncidentStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SeverityBadge, StatusBadge } from "./[id]/badges";
import { formatClock, formatDateTime, incidentSummary, STATUS_LABEL } from "./[id]/display";
import { LIST_POLL_MS, useIncidents } from "./use-incidents";

/** Thứ tự nút lọc theo vòng đời incident. */
const STATUS_ORDER: IncidentStatus[] = [
  "new",
  "diagnosing",
  "uncertain",
  "awaiting_approval",
  "executing",
  "resolved",
  "rejected",
  "expired",
  "failed",
];

function parseStatus(value: string | null): IncidentStatus | null {
  return value && (STATUS_ORDER as string[]).includes(value) ? (value as IncidentStatus) : null;
}

/** Service nghi phạm = root cause agent kết luận; chưa có thì là service phát alert đầu tiên. */
function suspect(inc: Incident): { name: string; confirmed: boolean } | null {
  if (inc.root_cause) return { name: inc.root_cause, confirmed: true };
  return inc.services[0] ? { name: inc.services[0], confirmed: false } : null;
}

export function IncidentList() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const filter = parseStatus(searchParams.get("status"));
  const { data, error, loading, updatedAt, refresh } = useIncidents();

  const counts = useMemo(() => {
    const c = Object.fromEntries(STATUS_ORDER.map((s) => [s, 0])) as Record<IncidentStatus, number>;
    for (const inc of data ?? []) c[inc.status] += 1;
    return c;
  }, [data]);

  const rows = useMemo(() => (data ?? []).filter((inc) => !filter || inc.status === filter), [data, filter]);

  const setFilter = (status: IncidentStatus | null) => {
    router.replace(status ? `${pathname}?status=${status}` : pathname, { scroll: false });
  };

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Danh sách incident</h1>
          <p className="text-sm text-muted-foreground">
            Mới nhất trước · tự làm mới mỗi {LIST_POLL_MS / 1000} giây
            {updatedAt ? ` · cập nhật lúc ${formatClock(updatedAt)}` : ""}
            {USE_MOCKS ? " · dữ liệu mock" : ""}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refresh}>
          <RefreshCwIcon />
          Làm mới
        </Button>
      </div>

      <div role="group" aria-label="Lọc theo trạng thái" className="flex flex-wrap gap-1.5">
        <FilterChip active={!filter} onClick={() => setFilter(null)} label="Tất cả" count={data?.length ?? 0} />
        {STATUS_ORDER.map((s) => (
          <FilterChip
            key={s}
            active={filter === s}
            onClick={() => setFilter(filter === s ? null : s)}
            label={STATUS_LABEL[s]}
            count={counts[s]}
          />
        ))}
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

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-3">Incident</TableHead>
              <TableHead>Service nghi phạm</TableHead>
              <TableHead>Trạng thái</TableHead>
              <TableHead>Severity</TableHead>
              <TableHead className="pr-3">Thời gian mở</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && !data ? (
              Array.from({ length: 4 }, (_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: 5 }, (_, j) => (
                    <TableCell key={j} className="first:pl-3 last:pr-3">
                      <Skeleton className="h-5 w-full max-w-40" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                  {data === null
                    ? "Chưa có dữ liệu."
                    : filter
                      ? `Không có incident ở trạng thái "${STATUS_LABEL[filter]}".`
                      : "Chưa có incident nào."}
                </TableCell>
              </TableRow>
            ) : (
              rows.map((inc) => <IncidentRow key={inc.id} inc={inc} onOpen={() => router.push(`/incidents/${inc.id}`)} />)
            )}
          </TableBody>
        </Table>
      </div>
    </main>
  );
}

function IncidentRow({ inc, onOpen }: { inc: Incident; onOpen: () => void }) {
  const s = suspect(inc);
  const summary = incidentSummary(inc);
  const others = inc.services.filter((name) => name !== s?.name);
  return (
    <TableRow className="cursor-pointer" onClick={onOpen}>
      <TableCell className="pl-3">
        <Link
          href={`/incidents/${inc.id}`}
          onClick={(e) => e.stopPropagation()}
          className="font-mono text-sm font-medium underline-offset-4 hover:underline"
        >
          {inc.id}
        </Link>
        {summary ? <div className="max-w-64 truncate text-xs text-muted-foreground">{summary}</div> : null}
      </TableCell>
      <TableCell>
        {s ? (
          <>
            <span className="font-medium">{s.name}</span>
            {!s.confirmed ? <span className="ml-1 text-xs text-muted-foreground">(chưa có RCA)</span> : null}
            {others.length ? (
              <div className="max-w-56 truncate text-xs text-muted-foreground">Ảnh hưởng: {others.join(", ")}</div>
            ) : null}
          </>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>
        <StatusBadge status={inc.status} />
      </TableCell>
      <TableCell>
        <SeverityBadge severity={inc.severity} />
      </TableCell>
      <TableCell className="pr-3 whitespace-nowrap tabular-nums">{formatDateTime(inc.opened_at)}</TableCell>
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
