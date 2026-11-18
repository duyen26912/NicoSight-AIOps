// Khối dữ liệu đầu vào của màn chi tiết (MVP-12, wireframe 2.4): đường lan truyền, alert đã gom, evidence, timeline.
// Dạng nội dung tab (không bọc Card) để màn chi tiết vừa một màn hình desktop.
import { ArrowRightIcon, BellIcon, FileSearchIcon, HistoryIcon } from "lucide-react";
import type { ReactNode } from "react";

import { SeverityBadge } from "@/components/incident-badges";
import { EVIDENCE_SOURCE_LABEL, formatDateTime } from "@/components/incident-display";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Alert, Evidence, EvidenceSource, IncidentDetail, TimelineEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

export function SectionTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{children}</h3>
      {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function EmptyState({ icon: Icon, children }: { icon: typeof BellIcon; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center text-sm text-muted-foreground">
      <Icon className="size-6 text-muted-foreground/70" aria-hidden />
      {children}
    </div>
  );
}

/** Topology rút gọn: đường lan truyền agent kết luận (root → … → service người dùng thấy lỗi). */
export function PropagationPath({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  const root = rca?.root_cause ?? null;
  const path = rca?.propagation_path.length ? rca.propagation_path : root ? [root] : incident.services;
  return (
    <section>
      <SectionTitle
        hint={
          rca?.propagation_path.length
            ? "Mũi tên chỉ hướng lỗi lan, từ service nghi lỗi tới service người dùng thấy lỗi."
            : "Chưa có đường lan truyền từ chẩn đoán; đang hiện các service có alert."
        }
      >
        Đường lan truyền
      </SectionTitle>
      {path.length ? (
        <ol className="flex flex-wrap items-center gap-2">
          {path.map((svc, i) => (
            <li key={`${svc}-${i}`} className="flex items-center gap-2">
              {i > 0 ? <ArrowRightIcon className="size-4 text-muted-foreground" aria-label="lan tới" /> : null}
              <span
                className={cn(
                  "rounded-md border px-2.5 py-1 font-mono text-sm",
                  svc === root ? "border-critical/40 bg-critical/10 font-semibold text-critical" : "bg-card",
                )}
              >
                {svc}
                {svc === root ? <span className="ml-1.5 font-sans text-xs">· nghi lỗi</span> : null}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-muted-foreground">Chưa xác định service nào.</p>
      )}
    </section>
  );
}

function AlertState({ alert }: { alert: Alert }) {
  const firing = alert.status === "firing";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs">
      <span className={cn("size-2 rounded-full", firing ? "bg-critical" : "bg-success")} aria-hidden />
      {firing ? (alert.acknowledged ? "firing · đã ack" : "firing") : "resolved"}
    </span>
  );
}

const STICKY_HEAD = "sticky top-0 z-10 bg-card text-xs font-semibold tracking-wide text-muted-foreground uppercase";

export function AlertsTable({ alerts }: { alerts: Alert[] }) {
  const sorted = [...alerts].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  if (!sorted.length) return <EmptyState icon={BellIcon}>Không có alert.</EmptyState>;
  return (
    <div>
      <p className="px-4 pt-3 pb-1 text-xs text-muted-foreground">Alert trùng (cùng fingerprint) không tạo dòng mới.</p>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className={cn(STICKY_HEAD, "pl-4")}>Alert</TableHead>
            <TableHead className={STICKY_HEAD}>Service</TableHead>
            <TableHead className={STICKY_HEAD}>Mức độ</TableHead>
            <TableHead className={STICKY_HEAD}>Trạng thái</TableHead>
            <TableHead className={cn(STICKY_HEAD, "pr-4")}>Bắt đầu</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.map((a) => (
            <TableRow key={a.id}>
              <TableCell className="max-w-80 min-w-56 pl-4 whitespace-normal">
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
    </div>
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
    <li className="rounded-lg border bg-muted/30 p-2.5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <code className="rounded bg-card px-1.5 py-0.5 font-semibold ring-1 ring-border">{ev.id}</code>
        {ev.service ? <span className="font-mono text-muted-foreground">{ev.service}</span> : null}
        {ev.observed_at ? <span className="text-muted-foreground">{formatDateTime(ev.observed_at)}</span> : null}
      </div>
      <p className="mt-1.5 text-sm">{ev.text}</p>
      {ref ? (
        <p className="mt-1 truncate font-mono text-xs text-muted-foreground" title={ref}>
          {ref}
        </p>
      ) : null}
    </li>
  );
}

export function EvidenceGrid({ evidence }: { evidence: Evidence[] }) {
  const groups = SOURCES.map((s) => ({ source: s, items: evidence.filter((e) => e.source === s) })).filter((g) => g.items.length);
  if (!groups.length) {
    return <EmptyState icon={FileSearchIcon}>Chưa có evidence (chẩn đoán chưa chạy hoặc không tìm được bằng chứng).</EmptyState>;
  }
  return (
    <div className="space-y-3 p-4">
      <p className="text-xs text-muted-foreground">
        Mỗi evidence có ID để kiểm tra lại; evidence không có thật trong dữ liệu đã bị loại (grounding check).
      </p>
      <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
        {groups.map((g) => (
          <section key={g.source}>
            <SectionTitle>
              {EVIDENCE_SOURCE_LABEL[g.source]} ({g.items.length})
            </SectionTitle>
            <ul className="space-y-2">
              {g.items.map((ev) => (
                <EvidenceItem key={ev.id} ev={ev} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

export function TimelineList({ events }: { events: TimelineEvent[] }) {
  const sorted = [...events].sort((a, b) => b.at.localeCompare(a.at));
  if (!sorted.length) return <EmptyState icon={HistoryIcon}>Chưa có sự kiện nào.</EmptyState>;
  return (
    <ol className="relative space-y-3 p-4 before:absolute before:top-6 before:bottom-6 before:left-[21px] before:w-px before:bg-border">
      {sorted.map((e, i) => (
        <li key={`${e.at}-${i}`} className="relative flex gap-3">
          <span className="relative z-10 mt-1.5 size-2.5 shrink-0 rounded-full bg-primary ring-4 ring-card" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="text-sm">{e.message}</p>
            <p className="text-xs text-muted-foreground">
              <span className="tabular-nums">{formatDateTime(e.at)}</span> · <span className="font-mono">{e.kind}</span>
              {e.alert_id ? <> · alert {e.alert_id}</> : null}
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
