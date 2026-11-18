"use client";

// Màn Audit log (MVP-16): trạng thái hash chain + bộ lọc (giữ trên URL) + bảng bản ghi mới nhất trước + drawer chi tiết.
// Chỉ đọc: GET /audit, không có thao tác sửa / xoá. Bố cục, bộ lọc, phân trang dùng chung với danh sách incident (MVP-11).
import { AlertTriangleIcon, LockIcon, RefreshCwIcon, ShieldAlertIcon, ShieldCheckIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { formatClock, formatDateTime } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { USE_MOCKS } from "@/lib/auth";
import type { AuditLog, AuditRecord } from "@/lib/types";
import { cn } from "@/lib/utils";

import { IncidentSearch } from "../incidents/filter-bar";
import { AUDIT_LIMIT } from "./audit-api";
import { AuditDetail } from "./audit-detail";
import { AUDIT_FILTER_GRID, AuditFilterBar } from "./audit-filter-bar";
import {
  actionClass,
  actionLabel,
  OUTCOME_CLASS,
  OUTCOME_LABEL,
  RESOURCE_LABEL,
  resourceType,
  roleLabel,
  summaryOf,
} from "./display";
import { applyAuditFilters, distinctValues, hasActiveFilters, useAuditFilters } from "./filters";
import { AUDIT_POLL_MS, useAuditLog } from "./use-audit";

const COLUMNS = 7;
const PAGE_SIZE = 15;

export function AuditView() {
  const { filters, setFilter, clearFilters } = useAuditFilters();
  const { data, error, loading, updatedAt, refresh } = useAuditLog();
  const [selected, setSelected] = useState<AuditRecord | null>(null);

  const items = useMemo(() => data?.items ?? [], [data]);
  const rows = useMemo(() => applyAuditFilters(items, filters), [items, filters]);
  const actors = useMemo(() => distinctValues(items, "actor"), [items]);
  const actions = useMemo(() => distinctValues(items, "action"), [items]);
  const { pageRows, ...pager } = usePagination(rows, PAGE_SIZE, JSON.stringify(filters));

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Audit log"
        description={
          <>
            Lịch sử thao tác đăng nhập, đề xuất, duyệt, thực thi và chaos · tự làm mới mỗi {AUDIT_POLL_MS / 1000} giây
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
            Không tải được audit log: {error.message}
            {data ? " — đang hiển thị dữ liệu lần tải trước." : ""}
          </span>
        </div>
      ) : null}

      <ChainStatus data={data} />

      <Card className="gap-0 py-0">
        <CardHeader className={cn("flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6 xl:grid", AUDIT_FILTER_GRID)}>
          <div className="flex min-w-0 flex-col gap-1 xl:col-span-5">
            <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
              Bản ghi
              {data ? (
                <span className="text-sm font-normal text-muted-foreground tabular-nums">
                  {rows.length} / {items.length}
                </span>
              ) : null}
            </CardTitle>
            <CardDescription className="flex items-center gap-1.5">
              <LockIcon className="size-3.5" />
              Chỉ đọc · mới nhất trước · bấm một dòng để xem chi tiết
            </CardDescription>
          </div>
          <div className="w-full sm:w-80 xl:w-full">
            <IncidentSearch
              value={filters.q}
              onChange={(q) => setFilter("q", q)}
              ariaLabel="Tìm bản ghi audit"
              placeholder="#id, actor, resource, mã lỗi…"
            />
          </div>
        </CardHeader>

        <CardContent className="border-b py-4 md:px-6">
          <AuditFilterBar
            filters={filters}
            actors={actors}
            actions={actions}
            setFilter={setFilter}
            clearFilters={clearFilters}
          />
        </CardContent>

        <Table>
          <TableHeader className="bg-muted/60 [&_th]:h-11 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-16 pl-4 md:pl-6">ID</TableHead>
              <TableHead>Thời gian</TableHead>
              <TableHead>Actor</TableHead>
              <TableHead>Hành động</TableHead>
              <TableHead>Resource</TableHead>
              <TableHead>Kết quả</TableHead>
              <TableHead className="pr-4 md:pr-6">Tóm tắt</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading && !data ? (
              Array.from({ length: 5 }, (_, i) => (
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
                      Không có bản ghi khớp bộ lọc.{" "}
                      <Button variant="link" size="sm" className="h-auto p-0" onClick={clearFilters}>
                        Xoá bộ lọc
                      </Button>
                    </>
                  ) : (
                    "Chưa có bản ghi audit nào."
                  )}
                </TableCell>
              </TableRow>
            ) : (
              pageRows.map((r) => (
                <AuditRow key={r.id} r={r} broken={data?.broken_at === r.id} onOpen={() => setSelected(r)} />
              ))
            )}
          </TableBody>
        </Table>

        {rows.length > 0 ? <TablePagination {...pager} shown={pageRows.length} unit="bản ghi" /> : null}
      </Card>

      <AuditDetail record={selected} onClose={() => setSelected(null)} />
    </main>
  );
}

/** Kết quả kiểm hash chain trên toàn bộ log (backend tính), kèm cảnh báo khi chỉ tải được phần mới nhất. */
function ChainStatus({ data }: { data: AuditLog | null }) {
  if (!data) return null;
  const truncated = data.items.length >= AUDIT_LIMIT;
  if (!data.chain_ok) {
    return (
      <div
        role="alert"
        className="flex items-start gap-2 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"
      >
        <ShieldAlertIcon className="mt-0.5 size-4 shrink-0" />
        <span>
          <strong>Hash chain bị phá</strong> từ bản ghi #{data.broken_at ?? "?"}: audit log đã bị sửa ngoài hệ thống. Báo
          Tech Lead và kiểm lại bằng <code className="font-mono">scripts/verify_audit_chain.py</code>.
        </span>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
      <ShieldCheckIcon className="size-4 shrink-0" />
      <span>Hash chain hợp lệ: không bản ghi nào bị sửa hoặc xoá.</span>
      {truncated ? (
        <span className="text-emerald-700 dark:text-emerald-300">
          · Bảng chỉ hiện {AUDIT_LIMIT} bản ghi mới nhất (backend giới hạn).
        </span>
      ) : null}
    </div>
  );
}

function AuditRow({ r, broken, onOpen }: { r: AuditRecord; broken: boolean; onOpen: () => void }) {
  const role = roleLabel(r);
  const summary = summaryOf(r);
  return (
    <TableRow
      className={cn(
        "cursor-pointer",
        r.outcome === "blocked" && "bg-red-50/60 hover:bg-red-50 dark:bg-red-950/30 dark:hover:bg-red-950/50",
        broken && "outline outline-2 -outline-offset-2 outline-red-500",
      )}
      onClick={onOpen}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpen();
        }
      }}
      tabIndex={0}
      aria-label={`Xem chi tiết bản ghi ${r.id}`}
    >
      <TableCell className="pl-4 font-mono text-xs md:pl-6 text-muted-foreground tabular-nums">#{r.id}</TableCell>
      <TableCell className="whitespace-nowrap tabular-nums">{formatDateTime(r.at)}</TableCell>
      <TableCell>
        <span className="font-mono text-sm">{r.actor}</span>
        {role ? <div className="text-xs text-muted-foreground">{role}</div> : null}
      </TableCell>
      <TableCell>
        <Badge variant="outline" className={actionClass(r.action)}>
          {actionLabel(r.action)}
        </Badge>
      </TableCell>
      <TableCell>
        <div className="text-xs text-muted-foreground">{RESOURCE_LABEL[resourceType(r)]}</div>
        {r.target ? <div className="max-w-48 truncate font-mono text-sm">{r.target}</div> : null}
      </TableCell>
      <TableCell>
        <Badge variant="outline" className={OUTCOME_CLASS[r.outcome]}>
          {OUTCOME_LABEL[r.outcome]}
        </Badge>
      </TableCell>
      <TableCell className="pr-4 md:pr-6">
        {summary ? (
          <div className="max-w-64 truncate text-sm text-muted-foreground" title={summary}>
            {summary}
          </div>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
    </TableRow>
  );
}
