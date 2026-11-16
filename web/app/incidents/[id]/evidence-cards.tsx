// Khối dữ liệu đầu vào của màn chi tiết (MVP-12, wireframe 2.4): đường lan truyền, alert đã gom, evidence.
import { ArrowRightIcon } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Alert, Evidence, EvidenceSource, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SeverityBadge } from "./badges";
import { EVIDENCE_SOURCE_LABEL, formatDateTime } from "./display";

/** Topology rút gọn: đường lan truyền agent kết luận (root → … → service người dùng thấy lỗi). */
export function PropagationCard({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  const root = rca?.root_cause ?? null;
  const path = rca?.propagation_path.length ? rca.propagation_path : root ? [root] : incident.services;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Đường lan truyền</CardTitle>
        <CardDescription>
          {rca?.propagation_path.length
            ? "Mũi tên chỉ hướng lỗi lan, từ service nghi lỗi tới service người dùng thấy lỗi."
            : "Chưa có đường lan truyền từ chẩn đoán; đang hiện các service có alert."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {path.length ? (
          <ol className="flex flex-wrap items-center gap-2">
            {path.map((svc, i) => (
              <li key={`${svc}-${i}`} className="flex items-center gap-2">
                {i > 0 ? <ArrowRightIcon className="size-4 text-muted-foreground" aria-label="lan tới" /> : null}
                <span
                  className={cn(
                    "rounded-md border px-3 py-1.5 font-mono text-sm",
                    svc === root
                      ? "border-red-400 bg-red-50 font-semibold text-red-800 dark:border-red-700 dark:bg-red-950 dark:text-red-200"
                      : "bg-background",
                  )}
                >
                  {svc}
                  {svc === root ? <span className="ml-1.5 font-sans text-xs">· nghi lỗi</span> : null}
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-muted-foreground">Chưa xác định service nào.</p>
        )}
      </CardContent>
    </Card>
  );
}

function AlertState({ alert }: { alert: Alert }) {
  const firing = alert.status === "firing";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs">
      <span
        className={cn("size-2 rounded-full", firing ? "bg-red-500" : "bg-emerald-500")}
        aria-hidden
      />
      {firing ? (alert.acknowledged ? "firing · đã ack" : "firing") : "resolved"}
    </span>
  );
}

export function AlertsCard({ alerts }: { alerts: Alert[] }) {
  const sorted = [...alerts].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Alert đã gom ({alerts.length})</CardTitle>
        <CardDescription>Alert trùng (cùng fingerprint) không tạo dòng mới.</CardDescription>
      </CardHeader>
      <CardContent className="px-0">
        {sorted.length ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Alert</TableHead>
                <TableHead>Service</TableHead>
                <TableHead>Mức độ</TableHead>
                <TableHead>Trạng thái</TableHead>
                <TableHead className="pr-4">Bắt đầu</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sorted.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="max-w-72 pl-4 whitespace-normal">
                    <div className="font-medium">{a.name}</div>
                    {a.summary ? <div className="text-xs text-muted-foreground">{a.summary}</div> : null}
                    <div className="text-xs text-muted-foreground">nguồn: {a.source}</div>
                  </TableCell>
                  <TableCell className="font-mono text-xs">{a.service ?? "—"}</TableCell>
                  <TableCell>
                    <SeverityBadge severity={a.severity} />
                  </TableCell>
                  <TableCell>
                    <AlertState alert={a} />
                  </TableCell>
                  <TableCell className="pr-4 text-xs tabular-nums">{formatDateTime(a.starts_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <p className="px-4 text-muted-foreground">Không có alert.</p>
        )}
      </CardContent>
    </Card>
  );
}

const SOURCES: EvidenceSource[] = ["metrics", "logs", "traces", "topology"];

function refText(ref: Record<string, unknown>): string | null {
  const parts = Object.entries(ref)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`);
  return parts.length ? parts.join(" · ") : null;
}

function EvidenceItem({ ev }: { ev: Evidence }) {
  const ref = refText(ev.ref);
  return (
    <li className="rounded-md border bg-muted/30 p-2.5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <code className="rounded bg-background px-1.5 py-0.5 font-semibold ring-1 ring-border">{ev.id}</code>
        {ev.service ? <span className="font-mono text-muted-foreground">{ev.service}</span> : null}
        {ev.observed_at ? <span className="text-muted-foreground">{formatDateTime(ev.observed_at)}</span> : null}
      </div>
      <p className="mt-1.5 text-sm">{ev.text}</p>
      {ref ? <p className="mt-1 truncate font-mono text-xs text-muted-foreground" title={ref}>{ref}</p> : null}
    </li>
  );
}

export function EvidenceCard({ evidence }: { evidence: Evidence[] }) {
  const groups = SOURCES.map((s) => ({ source: s, items: evidence.filter((e) => e.source === s) })).filter(
    (g) => g.items.length,
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence ({evidence.length})</CardTitle>
        <CardDescription>
          Mỗi evidence có ID để kiểm tra lại; evidence không có thật trong dữ liệu đã bị loại (grounding check).
        </CardDescription>
      </CardHeader>
      <CardContent>
        {groups.length ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {groups.map((g) => (
              <section key={g.source}>
                <h3 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                  {EVIDENCE_SOURCE_LABEL[g.source]}
                </h3>
                <ul className="space-y-2">
                  {g.items.map((ev) => (
                    <EvidenceItem key={ev.id} ev={ev} />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        ) : (
          <p className="text-muted-foreground">Chưa có evidence (chẩn đoán chưa chạy hoặc không tìm được bằng chứng).</p>
        )}
      </CardContent>
    </Card>
  );
}
