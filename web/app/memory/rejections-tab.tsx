"use client";

// Tab "Lý do bị từ chối" (G4-15): mọi lý do Team Lead ghi khi từ chối đề xuất (memory G4-10), mới nhất trước.
// Lọc theo service / hành động / trạng thái + tìm kiếm; link tới incident gốc và incident agent trích gần nhất.
// Nút Thu hồi chỉ hiện với Team Lead và lý do còn hiệu lực; backend vẫn chặn SRE (403) nếu gọi thẳng API.
import { ArchiveXIcon, BrainIcon, CircleCheckIcon, CloudOffIcon, SearchXIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { StateBadge } from "@/components/incident-badges";
import { formatDateTime } from "@/components/incident-display";
import { EmptyTableRow } from "@/components/states/empty-state";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MEMORY_VI } from "@/lib/i18n";
import type { RejectionMemoryItem, RejectionStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

import { Field, FilterSelect, IncidentSearch } from "../incidents/filter-bar";
import {
  applyRejectionFilters,
  distinctActions,
  distinctServices,
  EMPTY_FILTERS,
  hasActiveFilters,
  REJECTION_STATUS_LABEL,
  REJECTION_STATUS_ORDER,
  type RejectionFilters,
} from "./display";
import { rejectionActionText, RetractDialog } from "./retract-dialog";

const PAGE_SIZE = 10;
const ALL = "all";

const STATUS_STYLE: Record<RejectionStatus, { icon: typeof CircleCheckIcon; className: string }> = {
  active: { icon: CircleCheckIcon, className: "border-success/30 bg-success/10 text-success" },
  retracted: { icon: ArchiveXIcon, className: "border-border bg-muted text-muted-foreground" },
};

export function RejectionStatusBadge({ status }: { status: RejectionStatus }) {
  const s = STATUS_STYLE[status];
  return (
    <StateBadge icon={s.icon} className={s.className}>
      {REJECTION_STATUS_LABEL[status]}
    </StateBadge>
  );
}

export function RejectionsTab({
  items,
  loading,
  loaded,
  isLead,
  onRetracted,
  onReload,
}: {
  items: RejectionMemoryItem[];
  loading: boolean;
  /** Đã tải thành công ít nhất một lần (phân biệt "trống" với "chưa tải được"). */
  loaded: boolean;
  isLead: boolean;
  onRetracted: (item: RejectionMemoryItem) => void;
  onReload: () => void;
}) {
  const [filters, setFilters] = useState<RejectionFilters>(EMPTY_FILTERS);
  const [retracting, setRetracting] = useState<RejectionMemoryItem | null>(null);
  const set = <K extends keyof RejectionFilters>(k: K, v: RejectionFilters[K]) => setFilters((f) => ({ ...f, [k]: v }));

  const rows = useMemo(() => applyRejectionFilters(items, filters), [items, filters]);
  const services = useMemo(() => distinctServices(items), [items]);
  const actions = useMemo(() => distinctActions(items), [items]);
  const { pageRows, ...pager } = usePagination(rows, PAGE_SIZE, JSON.stringify(filters));
  const columns = isLead ? 7 : 6;

  const all = { value: ALL, label: "Tất cả" };
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b py-4 md:px-6">
        <div className="flex min-w-0 flex-col gap-(--title-gap)">
          <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
            {MEMORY_VI.rejections}
            {loaded ? (
              <span className="text-sm font-normal text-muted-foreground tabular-nums">
                {rows.length} / {items.length}
              </span>
            ) : null}
          </CardTitle>
          <CardDescription>
            Agent đọc lại các lý do còn hiệu lực khi chẩn đoán sự cố tương tự
            {isLead ? ". Thu hồi lý do sai hoặc lỗi thời để agent không dùng nữa" : ""}
          </CardDescription>
        </div>
        <div className="w-full sm:w-80">
          <IncidentSearch
            value={filters.q}
            onChange={(q) => set("q", q)}
            ariaLabel="Tìm lý do bị từ chối"
            placeholder="Lý do, service, incident, người từ chối…"
          />
        </div>
      </CardHeader>

      <CardContent className="border-b py-4 md:px-6">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-[repeat(3,minmax(0,12.5rem))_auto] md:items-end">
          <Field label="Service">
            <FilterSelect
              items={[all, ...services.map((s) => ({ value: s, label: s }))]}
              value={filters.service ?? ALL}
              onChange={(v) => set("service", v === ALL ? null : v)}
              ariaLabel="Lọc theo service"
            />
          </Field>
          <Field label="Hành động">
            <FilterSelect
              items={[all, ...actions.map((a) => ({ value: a, label: a.replace(/_/g, " ") }))]}
              value={filters.action ?? ALL}
              onChange={(v) => set("action", v === ALL ? null : v)}
              ariaLabel="Lọc theo hành động"
            />
          </Field>
          <Field label="Trạng thái">
            <FilterSelect
              items={[all, ...REJECTION_STATUS_ORDER.map((s) => ({ value: s, label: REJECTION_STATUS_LABEL[s] }))]}
              value={filters.status ?? ALL}
              onChange={(v) => set("status", v === ALL ? null : (v as RejectionStatus))}
              ariaLabel="Lọc theo trạng thái"
            />
          </Field>
          {hasActiveFilters(filters) ? (
            <Button variant="ghost" size="sm" className="justify-self-start" onClick={() => setFilters(EMPTY_FILTERS)}>
              <XIcon aria-hidden />
              Xoá bộ lọc
            </Button>
          ) : null}
        </div>
      </CardContent>

      <Table>
        <TableHeader className="bg-muted/60 [&_th]:h-11 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-4 md:pl-6">Từ chối lúc</TableHead>
            <TableHead>Hành động</TableHead>
            <TableHead>Service / root cause</TableHead>
            <TableHead>Lý do</TableHead>
            <TableHead>Agent đã trích</TableHead>
            <TableHead className={cn(!isLead && "pr-4 md:pr-6")}>Trạng thái</TableHead>
            {isLead ? <TableHead className="pr-4 text-right md:pr-6">Thao tác</TableHead> : null}
          </TableRow>
        </TableHeader>
        <TableBody>
          {loading && !loaded ? (
            Array.from({ length: 3 }, (_, i) => (
              <TableRow key={i}>
                {Array.from({ length: columns }, (_, j) => (
                  <TableCell key={j} className="first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6">
                    <Skeleton className="h-5 w-full max-w-32" />
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : rows.length === 0 ? (
            !loaded ? (
              <EmptyTableRow colSpan={columns} icon={CloudOffIcon}>
                Chưa tải được dữ liệu, xem thông báo lỗi phía trên.
              </EmptyTableRow>
            ) : hasActiveFilters(filters) ? (
              <EmptyTableRow
                colSpan={columns}
                icon={SearchXIcon}
                action={
                  <Button variant="outline" size="sm" onClick={() => setFilters(EMPTY_FILTERS)}>
                    Xoá bộ lọc
                  </Button>
                }
              >
                Không có lý do nào khớp bộ lọc.
              </EmptyTableRow>
            ) : (
              <EmptyTableRow colSpan={columns} icon={BrainIcon}>
                Chưa có lý do bị từ chối nào. Khi Team Lead từ chối một đề xuất, lý do sẽ được lưu ở đây.
              </EmptyTableRow>
            )
          ) : (
            pageRows.map((r) => <RejectionRow key={r.id} r={r} isLead={isLead} onRetract={() => setRetracting(r)} />)
          )}
        </TableBody>
      </Table>

      {rows.length > 0 ? <TablePagination {...pager} shown={pageRows.length} unit="lý do" /> : null}

      <RetractDialog
        item={retracting}
        onOpenChange={(open) => !open && setRetracting(null)}
        onRetracted={onRetracted}
        onConflict={onReload}
      />
    </Card>
  );
}

function IncidentLink({ id, className }: { id: string; className?: string }) {
  return (
    <Link href={`/incidents/${encodeURIComponent(id)}`} className={cn("font-mono text-link", className)}>
      {id}
    </Link>
  );
}

function RejectionRow({ r, isLead, onRetract }: { r: RejectionMemoryItem; isLead: boolean; onRetract: () => void }) {
  const retracted = r.status === "retracted";
  return (
    <TableRow className={cn("align-top", retracted && "text-muted-foreground")}>
      <TableCell className="pl-4 md:pl-6">
        <div className="text-sm whitespace-nowrap tabular-nums">{formatDateTime(r.rejected_at)}</div>
        <div className="text-xs text-muted-foreground">
          <span className="font-mono">{r.rejected_by ?? "—"}</span> từ chối
        </div>
        {r.requester ? (
          <div className="text-xs text-muted-foreground">
            <span className="font-mono">{r.requester}</span> đề xuất
          </div>
        ) : null}
        {r.incident_id ? <IncidentLink id={r.incident_id} className="text-xs" /> : null}
      </TableCell>
      <TableCell>
        <div className="text-sm" title={rejectionActionText(r)}>
          {r.action ? r.action.replace(/_/g, " ") : "—"}
          {r.action === "scale" && r.replicas != null ? ` về ${r.replicas} replica` : ""}
        </div>
        {r.target ? <div className="font-mono text-xs text-muted-foreground">deployment/{r.target}</div> : null}
        {r.proposal_id ? <div className="font-mono text-xs text-muted-foreground">{r.proposal_id}</div> : null}
      </TableCell>
      <TableCell>
        <div className="font-mono text-sm">{r.service ?? "—"}</div>
        {r.root_cause && r.root_cause !== r.service ? (
          <div className="text-xs text-muted-foreground">
            root cause <span className="font-mono">{r.root_cause}</span>
          </div>
        ) : null}
        {r.fault_type ? <div className="text-xs text-muted-foreground">Loại lỗi {r.fault_type}</div> : null}
      </TableCell>
      <TableCell>
        <p className={cn("line-clamp-3 max-w-80 min-w-52 text-sm whitespace-normal", retracted && "line-through decoration-muted-foreground/60")} title={r.reason}>
          {r.reason}
        </p>
        {r.retraction ? (
          <p className="mt-1 line-clamp-3 max-w-80 min-w-52 text-xs whitespace-normal text-muted-foreground" title={r.retraction.reason}>
            Thu hồi bởi <span className="font-mono">{r.retraction.retracted_by}</span> lúc {formatDateTime(r.retraction.retracted_at)}:{" "}
            {r.retraction.reason}
          </p>
        ) : null}
      </TableCell>
      <TableCell>
        <div className="text-sm tabular-nums">{r.cited_count} incident</div>
        {r.last_cited_incident_id ? (
          <div className="text-xs whitespace-normal text-muted-foreground">
            Gần nhất <IncidentLink id={r.last_cited_incident_id} />
            {r.last_cited_at ? <div className="tabular-nums">{formatDateTime(r.last_cited_at)}</div> : null}
          </div>
        ) : null}
      </TableCell>
      <TableCell className={cn(!isLead && "pr-4 md:pr-6")}>
        <RejectionStatusBadge status={r.status} />
      </TableCell>
      {isLead ? (
        <TableCell className="pr-4 text-right md:pr-6">
          {retracted ? null : (
            <Button variant="outline" size="sm" onClick={onRetract}>
              <ArchiveXIcon aria-hidden />
              Thu hồi
            </Button>
          )}
        </TableCell>
      ) : null}
    </TableRow>
  );
}
