"use client";

import { FileTextIcon, SearchXIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { FAULT_TYPE_LABEL, formatDateTime } from "@/components/incident-display";
import { EmptyTableRow } from "@/components/states/empty-state";
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MEMORY_VI, REMEDIATION_EFFECT_VI } from "@/lib/i18n";
import type { FaultType, PostMortemMemoryItem } from "@/lib/types";

import { postMortemHref } from "../incidents/[id]/detail-view";
import { Field, FilterSelect } from "../incidents/filter-bar";
import { filterPostMortems } from "./display";

const ALL = { value: "", label: "Tất cả" };
const HEADINGS = ["Incident", MEMORY_VI.service, MEMORY_VI.faultType, MEMORY_VI.remediation, "Kinh nghiệm", "Phiên bản", "Người lưu", "Ngày lưu", "RCA đã trích"];

export function PostMortemsTab({ items, loading }: { items: PostMortemMemoryItem[] | null; loading: boolean }) {
  const router = useRouter();
  const [service, setService] = useState("");
  const [fault, setFault] = useState("");
  const [showUnused, setShowUnused] = useState(true);
  const rows = filterPostMortems(items ?? [], service, fault, showUnused);
  const { pageRows, ...pager } = usePagination(rows, 10, JSON.stringify([service, fault, showUnused]));
  const services = [...new Set((items ?? []).flatMap((pm) => pm.service ? [pm.service] : []))].sort();
  const faults = [...new Set((items ?? []).flatMap((pm) => pm.fault_type ? [pm.fault_type] : []))].sort();
  // Keep a selected value visible if refreshed data has stopped offering it.
  if (service && !services.includes(service)) services.push(service);
  if (fault && !faults.includes(fault)) faults.push(fault);
  const filtered = service || fault || !showUnused;

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4 md:px-6">
        <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
          {MEMORY_VI.postmortems}
          {items ? <span className="text-sm font-normal text-muted-foreground tabular-nums">{rows.length} / {items.length}</span> : null}
        </CardTitle>
        <CardDescription>
          Mỗi incident hiển thị phiên bản đã lưu mới nhất. Agent tham khảo các bản SRE chọn làm kinh nghiệm khi chẩn đoán live.
        </CardDescription>
      </CardHeader>
      <CardContent className="border-b py-4 md:px-6">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(2,minmax(0,12rem))_auto] sm:items-end">
          <Field label={MEMORY_VI.service}>
            <FilterSelect items={[ALL, ...services.map((s) => ({ value: s, label: s }))]} value={service} onChange={setService} ariaLabel="Lọc theo service gốc" />
          </Field>
          <Field label={MEMORY_VI.faultType}>
            <FilterSelect items={[ALL, ...faults.map((f) => ({ value: f, label: FAULT_TYPE_LABEL[f as FaultType] ?? f }))]} value={fault} onChange={setFault} ariaLabel="Lọc theo loại lỗi" />
          </Field>
          <label className="col-span-2 flex min-h-8 items-center gap-2 text-sm sm:col-span-1">
            <input type="checkbox" className="size-4 accent-primary" checked={showUnused} onChange={(e) => setShowUnused(e.target.checked)} />
            Hiện bản không dùng
          </label>
        </div>
      </CardContent>
      <Table>
        <TableHeader className="bg-muted/60 [&_th]:h-11 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
          <TableRow className="hover:bg-transparent [&_th:first-child]:pl-4 md:[&_th:first-child]:pl-6 [&_th:last-child]:pr-4 md:[&_th:last-child]:pr-6">
            {HEADINGS.map((title) => <TableHead key={title}>{title}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {loading && !items ? (
            <TableRow>
              {HEADINGS.map((title) => <TableCell key={title}><Skeleton className="h-5 w-16" /></TableCell>)}
            </TableRow>
          ) : pageRows.length ? (
            pageRows.map((pm) => (
              <TableRow key={pm.id} className="cursor-pointer" onClick={() => router.push(postMortemHref(pm.incident_id))}>
                <TableCell className="pl-4 md:pl-6">
                  <Link
                    href={postMortemHref(pm.incident_id)}
                    onClick={(e) => e.stopPropagation()}
                    className="font-mono font-medium text-foreground no-underline hover:underline"
                  >
                    {pm.incident_id}
                  </Link>
                </TableCell>
                <TableCell className="font-mono">{pm.service ?? "—"}</TableCell>
                <TableCell>{pm.fault_type ? FAULT_TYPE_LABEL[pm.fault_type as FaultType] ?? pm.fault_type : "—"}</TableCell>
                <TableCell>{pm.remediation ? REMEDIATION_EFFECT_VI[pm.remediation] : "—"}</TableCell>
                <TableCell>
                  <Badge variant="outline" className={pm.in_memory ? "border-success/30 bg-success/10 text-success" : "text-muted-foreground"}>
                    {pm.in_memory ? MEMORY_VI.used : MEMORY_VI.unused}
                  </Badge>
                </TableCell>
                <TableCell className="tabular-nums">{pm.revision}</TableCell>
                <TableCell>{pm.saved_by}</TableCell>
                <TableCell className="tabular-nums">{formatDateTime(pm.saved_at)}</TableCell>
                <TableCell className="pr-4 tabular-nums md:pr-6">{pm.cited_count}</TableCell>
              </TableRow>
            ))
          ) : (
            <EmptyTableRow
              colSpan={HEADINGS.length}
              icon={filtered ? SearchXIcon : FileTextIcon}
              action={items?.length && filtered ? (
                <Button variant="outline" size="sm" onClick={() => { setService(""); setFault(""); setShowUnused(true); }}>
                  Xoá bộ lọc
                </Button>
              ) : undefined}
            >
              {!items ? "Chưa tải được danh sách post-mortem." : items.length ? "Không có post-mortem nào khớp bộ lọc." : "Chưa có post-mortem nào được lưu."}
            </EmptyTableRow>
          )}
        </TableBody>
      </Table>
      {rows.length ? <TablePagination {...pager} shown={pageRows.length} unit="bản" /> : null}
    </Card>
  );
}
