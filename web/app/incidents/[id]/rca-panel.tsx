// "Kết luận của AI" (MVP-12, wireframe 2.4): root service, fault type, độ tin cậy, đường lan truyền, nguồn evidence,
// top-5 nghi phạm kèm điểm BARO, giả thuyết đã loại — hoặc khung Không chắc + lý do khi confidence = uncertain.
import { CircleHelpIcon, LoaderCircleIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { IncidentStatus, RCAResult, Suspect } from "@/lib/types";
import { cn } from "@/lib/utils";

import {
  CONFIDENCE_LABEL,
  EVIDENCE_SOURCE_LABEL,
  FAULT_TYPE_LABEL,
  formatDateTime,
  UNCERTAIN_REASON_LABEL,
} from "./display";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8.5rem_1fr] gap-2 py-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 wrap-break-word">{children}</dd>
    </div>
  );
}

const fmt = (n: number | undefined) => (n === undefined ? "—" : n.toFixed(2));

function SuspectsTable({ suspects, root }: { suspects: Suspect[]; root: string | null }) {
  const max = Math.max(...suspects.map((s) => s.score), 0) || 1;
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold">Top-5 nghi phạm</h3>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-8">#</TableHead>
            <TableHead>Service</TableHead>
            <TableHead className="text-right">Điểm</TableHead>
            <TableHead className="text-right">BARO</TableHead>
            <TableHead className="hidden sm:table-cell">Bất thường từ</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {[...suspects]
            .sort((a, b) => a.rank - b.rank)
            .map((s) => (
              <TableRow key={s.service}>
                <TableCell className="tabular-nums">{s.rank}</TableCell>
                <TableCell>
                  <span className={cn("font-mono text-xs", s.service === root && "font-bold")}>{s.service}</span>
                  <div className="mt-1 h-1 rounded-full bg-muted" aria-hidden>
                    <div
                      className={cn("h-1 rounded-full", s.service === root ? "bg-red-500" : "bg-primary/50")}
                      style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }}
                    />
                  </div>
                </TableCell>
                <TableCell className="text-right tabular-nums">{fmt(s.score)}</TableCell>
                <TableCell className="text-right tabular-nums">{fmt(s.per_method.baro)}</TableCell>
                <TableCell className="hidden text-xs tabular-nums sm:table-cell">
                  {s.first_anomaly_at ? formatDateTime(s.first_anomaly_at) : "—"}
                </TableCell>
              </TableRow>
            ))}
        </TableBody>
      </Table>
    </div>
  );
}

function NoResult({ status }: { status: IncidentStatus }) {
  const running = status === "new" || status === "diagnosing";
  return (
    <Card>
      <CardHeader>
        <CardTitle>Kết luận của AI</CardTitle>
      </CardHeader>
      <CardContent className="flex items-start gap-2 text-muted-foreground">
        {running ? <LoaderCircleIcon className="mt-0.5 size-4 shrink-0 animate-spin" aria-hidden /> : null}
        <p>
          {running
            ? "Đang chờ chẩn đoán. Kết quả sẽ tự hiện khi agent chạy xong (pipeline nền MVP-04)."
            : "Incident này chưa có kết quả chẩn đoán."}
        </p>
      </CardContent>
    </Card>
  );
}

export function RcaPanel({ rca, status }: { rca: RCAResult | null; status: IncidentStatus }) {
  if (!rca) return <NoResult status={status} />;
  const uncertain = rca.confidence === "uncertain";
  const sources = [...new Set(rca.evidence.map((e) => e.source))];
  const runs = rca.runs.length;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Kết luận của AI</CardTitle>
        {rca.summary ? <CardDescription>{rca.summary}</CardDescription> : null}
      </CardHeader>
      <CardContent className="space-y-4">
        {uncertain ? (
          <div className="rounded-lg border border-dashed border-amber-400 bg-amber-50/60 p-3 dark:border-amber-700 dark:bg-amber-950/40">
            <p className="flex items-center gap-2 font-semibold text-amber-900 dark:text-amber-200">
              <CircleHelpIcon className="size-4" aria-hidden />
              Không chắc
            </p>
            <p className="mt-1 text-amber-900 dark:text-amber-200">
              {rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "Agent không đủ căn cứ để kết luận."}
            </p>
            <p className="mt-2 text-xs text-amber-900/80 dark:text-amber-200/80">
              Không có đề xuất tự động. SRE điều tra tiếp và có thể tự tạo đề xuất trong danh sách thao tác cho phép.
            </p>
          </div>
        ) : null}

        <dl className="text-sm">
          <Row label="Root cause">
            {rca.root_cause ? <span className="font-mono font-semibold">{rca.root_cause}</span> : "—"}
          </Row>
          <Row label="Fault type">{rca.fault_type ? FAULT_TYPE_LABEL[rca.fault_type] : "—"}</Row>
          <Row label="Độ tin cậy">
            <span className={cn("font-semibold", uncertain && "text-amber-700 dark:text-amber-300")}>
              {CONFIDENCE_LABEL[rca.confidence]}
            </span>
            {runs > 1 ? <span className="text-muted-foreground"> · {runs} lần chạy</span> : null}
          </Row>
          <Row label="Đường lan truyền">
            {rca.propagation_path.length ? (
              <span className="font-mono text-xs">{rca.propagation_path.join(" → ")}</span>
            ) : (
              "—"
            )}
          </Row>
          <Row label="Nguồn evidence">
            {sources.length ? (
              <>
                {sources.map((s) => EVIDENCE_SOURCE_LABEL[s].toLowerCase()).join(", ")}
                <span className="text-muted-foreground"> ({rca.evidence.length} mục)</span>
              </>
            ) : (
              "—"
            )}
          </Row>
        </dl>

        {rca.top5.length ? <SuspectsTable suspects={rca.top5} root={rca.root_cause} /> : null}

        {rca.ruled_out.length ? (
          <div>
            <h3 className="mb-1 text-sm font-semibold">Giả thuyết đã loại</h3>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {rca.ruled_out.map((r) => (
                <li key={r.service}>
                  <span className="font-mono text-xs">{r.service}</span>: {r.reason}
                  {r.evidence_ids.length ? (
                    <span className="text-xs text-muted-foreground"> ({r.evidence_ids.join(", ")})</span>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-x-3 gap-y-1 border-t py-3 text-xs text-muted-foreground">
        <span>
          Model <span className="font-mono">{rca.model}</span>
        </span>
        <span>{rca.elapsed_s.toFixed(1)} s</span>
        <span>chi phí ${rca.cost_usd.toFixed(3)}</span>
        <span>chế độ {rca.mode}</span>
      </CardFooter>
    </Card>
  );
}
