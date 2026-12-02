// Tab "Top-5 & đã loại" (G5-22): 5 nghi phạm của tầng thống kê kèm KẾT LUẬN CỦA AGENT cho từng service (nguyên nhân
// gốc / đã loại + lý do / agent không nêu), và các service bị loại ngoài top-5. Điểm thống kê đo mức bất thường, không
// phải xác suất là nguyên nhân: service chịu lỗi lan truyền thường bất thường mạnh hơn nguồn lỗi.
import { CircleSlashIcon, CrosshairIcon, ExternalLinkIcon, InfoIcon, ListOrderedIcon } from "lucide-react";

import { formatDateTime } from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { verdictFor } from "./overview";

export function SuspectsPanel({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  if (!rca) return <EmptyState icon={ListOrderedIcon}>Chưa có kết quả chẩn đoán.</EmptyState>;
  const rows = [...rca.top5].sort((a, b) => a.rank - b.rank);
  const inTop = new Set(rows.map((s) => s.service));
  const outside = rca.ruled_out.filter((r) => !inTop.has(r.service));
  const max = Math.max(...rows.map((s) => s.score), 0) || 1;
  return (
    <div className="space-y-4 p-4">
      <p className="flex gap-2 rounded-lg bg-info/5 p-3 text-sm">
        <InfoIcon className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
        <span>
          <span className="font-semibold">Điểm thống kê ≠ kết luận.</span> Điểm (tầng thống kê, không LLM) đo mức bất thường của
          từng service; service chịu lỗi lan truyền thường bất thường mạnh hơn nguồn lỗi. Agent kiểm từng nghi phạm và chọn
          theo bằng chứng + topology.
          {rca.trace_url?.startsWith("https://") ? (
            <>
              {" "}
              <a href={rca.trace_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline">
                Các bước agent trên Langfuse
                <ExternalLinkIcon className="size-3.5" aria-hidden />
              </a>
            </>
          ) : null}
        </span>
      </p>
      {rows.length ? (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/60 hover:bg-muted/60">
                <TableHead className="w-14 pl-3 text-xs text-muted-foreground">Hạng</TableHead>
                <TableHead className="text-xs text-muted-foreground">Service</TableHead>
                <TableHead className="w-20 text-right text-xs text-muted-foreground">Điểm</TableHead>
                <TableHead className="w-36 text-xs text-muted-foreground">Bất thường từ</TableHead>
                <TableHead className="min-w-64 pr-3 text-xs text-muted-foreground">Kết luận của agent</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((s) => {
                const v = verdictFor(rca, s.service);
                const root = v.kind === "root";
                return (
                  <TableRow key={s.service} className={cn(root && "bg-critical/5 hover:bg-critical/10")}>
                    <TableCell className="pl-3 tabular-nums">{s.rank}</TableCell>
                    <TableCell className="min-w-44">
                      <span className={cn("font-mono text-sm", root && "font-semibold text-critical")}>{s.service}</span>
                      <div className="mt-1 h-1.5 rounded-full bg-muted" aria-hidden>
                        <div
                          className={cn("h-1.5 rounded-full", root ? "bg-critical" : "bg-primary/50")}
                          style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }}
                        />
                      </div>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{s.score.toFixed(2)}</TableCell>
                    <TableCell className="text-sm whitespace-nowrap tabular-nums">
                      {s.first_anomaly_at ? formatDateTime(s.first_anomaly_at) : "—"}
                    </TableCell>
                    <TableCell className="pr-3 text-sm whitespace-normal">
                      {v.kind === "root" ? (
                        <span className="inline-flex items-center gap-1.5 font-medium text-critical">
                          <CrosshairIcon className="size-4" aria-hidden />
                          Nguyên nhân gốc
                        </span>
                      ) : v.kind === "ruled_out" ? (
                        <span>
                          <span className="font-medium">Đã loại:</span> {v.reason}
                          {v.evidenceIds.length ? <span className="text-muted-foreground"> [{v.evidenceIds.join(", ")}]</span> : null}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">Agent không nêu</span>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      ) : (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">Tầng thống kê không thấy service bất thường.</p>
      )}
      {outside.length ? (
        <section className="space-y-2">
          <h3 className="text-sm font-semibold">Đã loại ngoài top-5</h3>
          <ul className="space-y-2">
            {outside.map((r) => (
              <li key={r.service} className="flex gap-2 rounded-lg border p-3 text-sm">
                <CircleSlashIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                <span>
                  <span className="font-mono font-semibold">{r.service}</span>: {r.reason}
                  {r.evidence_ids.length ? <span className="text-muted-foreground"> [{r.evidence_ids.join(", ")}]</span> : null}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
