"use client";

// Tab "Runbook" (G4-15): danh sách runbook trong kho RAG; bấm một dòng hoặc một mục để mở drawer xem nội dung
// (components/runbook-viewer.tsx, dùng chung với citation ở chi tiết incident, G4-13).
import { BookOpenIcon, CloudOffIcon } from "lucide-react";

import { formatDateTime } from "@/components/incident-display";
import { EmptyTableRow } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RunbookSummary } from "@/lib/types";

const COLUMNS = 5;

export function RunbooksTab({
  runbooks,
  loading,
  loaded,
  onOpen,
}: {
  runbooks: RunbookSummary[];
  loading: boolean;
  loaded: boolean;
  onOpen: (target: string) => void;
}) {
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4 md:px-6">
        <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
          Runbook
          {loaded ? <span className="text-sm font-normal text-muted-foreground tabular-nums">{runbooks.length}</span> : null}
        </CardTitle>
        <CardDescription>Quy trình xử lý agent tra cứu khi chẩn đoán, bấm một runbook hoặc một mục để xem nội dung</CardDescription>
      </CardHeader>
      <Table>
        <TableHeader className="bg-muted/60 [&_th]:h-11 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
          <TableRow className="hover:bg-transparent">
            <TableHead className="pl-4 md:pl-6">Runbook</TableHead>
            <TableHead>Loại lỗi</TableHead>
            <TableHead>Hành động được phép</TableHead>
            <TableHead>Các mục</TableHead>
            <TableHead className="pr-4 md:pr-6">Cập nhật</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {loading && !loaded ? (
            Array.from({ length: 4 }, (_, i) => (
              <TableRow key={i}>
                {Array.from({ length: COLUMNS }, (_, j) => (
                  <TableCell key={j} className="first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6">
                    <Skeleton className="h-5 w-full max-w-32" />
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : runbooks.length === 0 ? (
            <EmptyTableRow colSpan={COLUMNS} icon={loaded ? BookOpenIcon : CloudOffIcon}>
              {loaded ? "Kho chưa có runbook nào, chạy ingest để nạp knowledge/runbooks." : "Chưa tải được dữ liệu, xem thông báo lỗi phía trên."}
            </EmptyTableRow>
          ) : (
            runbooks.map((rb) => (
              <TableRow
                key={rb.id}
                className="cursor-pointer align-top"
                tabIndex={0}
                aria-label={`Xem runbook ${rb.title}`}
                onClick={() => onOpen(rb.id)}
                onKeyDown={(e) => {
                  if (e.target !== e.currentTarget) return;
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onOpen(rb.id);
                  }
                }}
              >
                <TableCell className="pl-4 md:pl-6">
                  <div className="text-sm font-medium">{rb.title}</div>
                  <div className="font-mono text-xs text-muted-foreground">{rb.id}</div>
                </TableCell>
                <TableCell className="font-mono text-sm">{rb.fault_type.join(", ") || "—"}</TableCell>
                <TableCell className="font-mono text-sm">{rb.allowed_actions.join(", ") || "—"}</TableCell>
                <TableCell>
                  <div className="flex max-w-96 flex-wrap gap-1">
                    {rb.sections.map((s) => (
                      <Badge
                        key={s.id}
                        render={<button type="button" />}
                        variant="outline"
                        className="cursor-pointer font-normal hover:bg-muted"
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpen(s.id);
                        }}
                      >
                        {s.heading}
                      </Badge>
                    ))}
                  </div>
                </TableCell>
                <TableCell className="pr-4 md:pr-6">
                  <div className="text-sm whitespace-nowrap tabular-nums">{formatDateTime(rb.updated_at)}</div>
                  {rb.with_vector ? null : <div className="text-xs text-muted-foreground">Chưa có vector</div>}
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </Card>
  );
}
