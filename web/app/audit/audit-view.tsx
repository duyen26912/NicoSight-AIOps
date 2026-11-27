"use client";

// Màn Audit log (MVP-16): trạng thái hash chain + bộ lọc (giữ trên URL) + bảng bản ghi mới nhất trước + drawer chi tiết.
// Chỉ đọc: GET /audit, không có thao tác sửa / xoá. Bố cục, bộ lọc, phân trang dùng chung với danh sách incident (MVP-11).
import {
  BanIcon,
  CircleAlertIcon,
  CircleCheckIcon,
  CloudOffIcon,
  DownloadIcon,
  HistoryIcon,
  RefreshCwIcon,
  ScrollTextIcon,
  SearchXIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  XIcon,
} from "lucide-react";
import { useMemo, useState } from "react";

import { formatDateTime } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { StatCard } from "@/components/stat-card";
import { EmptyTableRow } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { AuditLog, AuditRecord } from "@/lib/types";
import { cn } from "@/lib/utils";

import { IncidentSearch } from "../incidents/filter-bar";
import { RANGES } from "../incidents/filters";
import { AUDIT_LIMIT } from "./audit-api";
import { AuditDetail } from "./audit-detail";
import { AUDIT_FILTER_GRID, AuditFilterBar } from "./audit-filter-bar";
import {
  isSystemActor,
  RESOURCE_LABEL,
  resourceType,
  roleLabel,
  summaryOf,
} from "./display";
import { applyAuditFilters, distinctValues, hasActiveFilters, useAuditFilters } from "./filters";
import { ActionBadge, OutcomeBadge } from "./badges";
import { downloadCsv, summarize, volume, type VolumeBucket } from "./insights";
import { useAuditLog } from "./use-audit";
import { VolumeChart, VolumeLegend } from "./volume-chart";

const COLUMNS = 7;
const PAGE_SIZE = 10; // 10 bản ghi / trang, xem tiếp ở trang sau

export function AuditView() {
  const { filters, setFilter, clearFilters } = useAuditFilters();
  const { data, error, loading, fetching, updatedAt, pollMs, limit, loadOlder, refresh } = useAuditLog();
  const [selected, setSelected] = useState<AuditRecord | null>(null);

  const items = useMemo(() => data?.items ?? [], [data]);
  const rows = useMemo(() => applyAuditFilters(items, filters), [items, filters]);
  // Bấm một cột của biểu đồ lượng sự kiện → lọc thêm theo khoảng thời gian của cột đó (không ghi lên URL).
  const [bucket, setBucket] = useState<VolumeBucket | null>(null);
  const visible = useMemo(
    () => (bucket ? rows.filter((r) => Date.parse(r.at) >= bucket.start && Date.parse(r.at) < bucket.end) : rows),
    [rows, bucket],
  );
  const summary = useMemo(() => summarize(visible), [visible]);
  const nowMs = updatedAt?.getTime() ?? 0;
  const chart = useMemo(
    () => volume(rows, filters.range && nowMs ? { from: nowMs - RANGES[filters.range].ms, to: nowMs } : undefined),
    [rows, filters.range, nowMs],
  );
  const actors = useMemo(() => distinctValues(items, "actor"), [items]);
  const actions = useMemo(() => distinctValues(items, "action"), [items]);
  const { pageRows, ...pager } = usePagination(visible, PAGE_SIZE, `${JSON.stringify(filters)}|${bucket?.start ?? ""}`);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Nhật ký audit"
        description={
          <>
            <span className="block">Lịch sử thao tác đăng nhập, đề xuất, duyệt, thực thi và chaos</span>
            <MetaLine className="mt-1">
              <UpdateStatus pollMs={pollMs} realtime={false} updatedAt={updatedAt} fetching={fetching && !loading} />
            </MetaLine>
          </>
        }
        actions={
          <>
            <Button
              variant="outline"
              size="lg"
              className="bg-card"
              onClick={() => downloadCsv(visible)}
              disabled={!visible.length}
              title={`Tải ${visible.length} bản ghi đang lọc (CSV, mở được bằng Excel)`}
            >
              <DownloadIcon aria-hidden />
              Xuất CSV
            </Button>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh}>
              <RefreshCwIcon aria-hidden />
              Làm mới
            </Button>
          </>
        }
      />

      {error ? (
        <ErrorBanner
          error={error}
          what="audit log"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}

      <ChainStatus data={data} limit={limit} />

      {/* Tóm tắt theo bộ lọc đang áp dụng (PagerDuty Analytics). Bấm thẻ để lọc theo mục đó, bấm lại để bỏ. */}
      <section aria-label="Tóm tắt audit" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Tổng sự kiện" icon={ScrollTextIcon} tone="info" loading={loading && !data} value={data ? summary.total : "—"} footnote="Theo bộ lọc đang áp dụng" />
        <StatCard
          label="Bị chặn"
          icon={BanIcon}
          tone="critical"
          loading={loading && !data}
          value={data ? summary.blocked : "—"}
          valueClassName={cn(summary.blocked > 0 && "text-critical")}
          footnote="Sai vai trò, tự duyệt, ngoài allowlist"
          pressed={filters.outcome === "blocked"}
          onClick={() => setFilter("outcome", filters.outcome === "blocked" ? null : "blocked")}
        />
        <StatCard
          label="Lỗi"
          icon={CircleAlertIcon}
          tone="high"
          loading={loading && !data}
          value={data ? summary.error : "—"}
          footnote="Thao tác gặp lỗi khi chạy"
          pressed={filters.outcome === "error"}
          onClick={() => setFilter("outcome", filters.outcome === "error" ? null : "error")}
        />
        <StatCard
          label="Phê duyệt"
          icon={CircleCheckIcon}
          tone="success"
          loading={loading && !data}
          value={data ? summary.approvals : "—"}
          footnote="Team Lead duyệt thành công"
          pressed={filters.action === "proposal.approve"}
          onClick={() => setFilter("action", filters.action === "proposal.approve" ? null : "proposal.approve")}
        />
      </section>

      {/* Lượng sự kiện theo thời gian (Grafana Explore log volume). Bấm một cột để lọc bảng theo khoảng đó. */}
      <Card className="gap-3">
        <CardHeader>
          <div className="min-w-0">
            <CardTitle className="text-base font-medium">Lượng sự kiện</CardTitle>
            <CardDescription>Theo thời gian và kết quả, bấm một cột để xem các bản ghi trong khoảng đó</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <VolumeLegend />
            {bucket ? (
              <Button variant="outline" size="sm" onClick={() => setBucket(null)}>
                Đang xem {formatDateTime(new Date(bucket.start).toISOString())} – {formatDateTime(new Date(bucket.end).toISOString())}
                <XIcon aria-hidden />
              </Button>
            ) : null}
          </div>
          {chart.length ? (
            <VolumeChart data={chart} selected={bucket?.start ?? null} onSelect={setBucket} />
          ) : (
            <p className="py-8 text-center text-sm text-muted-foreground">{loading && !data ? "Đang tải…" : "Không có sự kiện nào theo bộ lọc này."}</p>
          )}
        </CardContent>
      </Card>

      <Card className="gap-0 py-0">
        <CardHeader className={cn("flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6 xl:grid", AUDIT_FILTER_GRID)}>
          <div className="flex min-w-0 flex-col gap-1 xl:col-span-6">
            <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
              Bản ghi
              {data ? (
                <span className="text-sm font-normal text-muted-foreground tabular-nums">
                  {visible.length} / {items.length}
                </span>
              ) : null}
            </CardTitle>
            <CardDescription>Chỉ đọc, mới nhất xếp trước, bấm một dòng để xem chi tiết</CardDescription>
          </div>
          <div className="w-full sm:w-80 xl:w-full">
            <IncidentSearch
              value={filters.q}
              onChange={(q) => setFilter("q", q)}
              ariaLabel="Tìm bản ghi audit"
              placeholder="#id, người thực hiện, đối tượng, mã lỗi…"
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
              <TableHead>Người thực hiện</TableHead>
              <TableHead>Hành động</TableHead>
              <TableHead>Đối tượng</TableHead>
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
            ) : visible.length === 0 ? (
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
                  Không có bản ghi khớp bộ lọc.
                </EmptyTableRow>
              ) : (
                <EmptyTableRow colSpan={COLUMNS} icon={ScrollTextIcon}>
                  Chưa có bản ghi audit nào.
                </EmptyTableRow>
              )
            ) : (
              pageRows.map((r) => (
                <AuditRow key={r.id} r={r} broken={data?.broken_at === r.id} onOpen={() => setSelected(r)} />
              ))
            )}
          </TableBody>
        </Table>

        {visible.length > 0 ? <TablePagination {...pager} shown={pageRows.length} unit="bản ghi" /> : null}
        {/* Đang hiện đủ `limit` bản ghi → có thể còn bản ghi cũ hơn trên backend (GET /audit không có offset). */}
        {data && data.items.length >= limit && loadOlder ? (
          <div className="flex flex-wrap items-center justify-center gap-2 border-t px-4 py-3 text-sm text-muted-foreground">
            Đang hiện {limit} bản ghi mới nhất.
            <Button variant="outline" size="sm" onClick={loadOlder} disabled={fetching}>
              <HistoryIcon aria-hidden />
              Tải bản ghi cũ hơn
            </Button>
          </div>
        ) : null}
      </Card>

      <AuditDetail record={selected} onClose={() => setSelected(null)} />
    </main>
  );
}

/** Kết quả kiểm hash chain trên toàn bộ log (backend tính), kèm cảnh báo khi chỉ tải được phần mới nhất. */
function ChainStatus({ data, limit }: { data: AuditLog | null; limit: number }) {
  if (!data) return null;
  const truncated = data.items.length >= limit;
  if (!data.chain_ok) {
    return (
      <div
        role="alert"
        className="flex items-start gap-2 rounded-lg border border-critical/30 bg-critical/10 px-3 py-2 text-sm text-critical"
      >
        <ShieldAlertIcon className="mt-0.5 size-4 shrink-0" />
        <span>
          <strong>Chuỗi hash bị phá</strong> từ bản ghi #{data.broken_at ?? "?"}: audit log đã bị sửa ngoài hệ thống. Báo
          Tech Lead và kiểm lại bằng <code className="font-mono">scripts/verify_audit_chain.py</code>.
        </span>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-sm text-success">
      <span className="inline-flex items-center gap-2">
        <ShieldCheckIcon className="size-4 shrink-0" />
        Chuỗi hash hợp lệ: không bản ghi nào bị sửa hoặc xoá
      </span>
      {truncated ? (
        <span className="text-success/80">
          Bảng chỉ hiện {limit} bản ghi mới nhất{limit >= AUDIT_LIMIT ? " (backend giới hạn)" : ""}
        </span>
      ) : null}
    </div>
  );
}

function AuditRow({ r, broken, onOpen }: { r: AuditRecord; broken: boolean; onOpen: () => void }) {
  // Bảng: actor hệ thống (system / agent / alertmanager) chỉ hiện tên, không thêm dòng "Hệ thống" (drawer vẫn có).
  const role = isSystemActor(r.actor) ? null : roleLabel(r);
  const summary = summaryOf(r);
  return (
    <TableRow
      className={cn(
        "cursor-pointer",
        broken && "outline outline-2 -outline-offset-2 outline-critical",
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
      {/* Chữ đồng đều: dòng chính 14px (mã định danh = mono), dòng phụ 12px xám luôn nằm DƯỚI dòng chính. */}
      <TableCell className="pl-4 font-mono text-sm text-muted-foreground tabular-nums md:pl-6">#{r.id}</TableCell>
      <TableCell className="text-sm whitespace-nowrap tabular-nums">{formatDateTime(r.at)}</TableCell>
      <TableCell>
        <div className="font-mono text-sm">{r.actor}</div>
        {role ? <div className="text-xs text-muted-foreground">{role}</div> : null}
      </TableCell>
      <TableCell>
        <ActionBadge action={r.action} />
      </TableCell>
      <TableCell>
        {r.target ? (
          <>
            <div className="max-w-48 truncate font-mono text-sm" title={r.target}>
              {r.target}
            </div>
            <div className="text-xs text-muted-foreground">{RESOURCE_LABEL[resourceType(r)]}</div>
          </>
        ) : (
          <div className="text-sm text-muted-foreground">{RESOURCE_LABEL[resourceType(r)]}</div>
        )}
      </TableCell>
      <TableCell>
        <OutcomeBadge outcome={r.outcome} />
      </TableCell>
      <TableCell className="pr-4 md:pr-6">
        {summary ? (
          <div className="max-w-64 truncate text-sm text-muted-foreground" title={summary}>
            {summary}
          </div>
        ) : (
          <span className="text-sm text-muted-foreground">—</span>
        )}
      </TableCell>
    </TableRow>
  );
}
