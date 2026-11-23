"use client";

// Khối dữ liệu đầu vào của màn chi tiết (MVP-12, wireframe 2.4): đường lan truyền, alert đã gom, evidence, timeline.
// Dạng nội dung tab (không bọc Card) để màn chi tiết vừa một màn hình desktop. Bấm thẻ evidence → drawer chi tiết bên phải.
import { ArrowRightIcon, BellIcon, ChevronRightIcon, FileSearchIcon, HistoryIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { SeverityBadge } from "@/components/incident-badges";
import { EVIDENCE_SOURCE_LABEL, formatDateTime } from "@/components/incident-display";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Alert, Evidence, EvidenceSource, IncidentDetail, RuledOut, TimelineEvent } from "@/lib/types";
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

/** Thẻ evidence rút gọn: nội dung tối đa 4 dòng, chuỗi dài không dấu cách (đường dẫn RPC, tên pod) vẫn xuống dòng. */
function EvidenceItem({ ev, onOpen }: { ev: Evidence; onOpen: (ev: Evidence) => void }) {
  const ref = refText(ev.ref);
  return (
    <li className="min-w-0">
      <button
        type="button"
        onClick={() => onOpen(ev)}
        aria-haspopup="dialog"
        aria-label={`Xem chi tiết evidence ${ev.id}`}
        className="group/ev block w-full min-w-0 cursor-pointer rounded-lg border bg-muted/30 p-2.5 text-left transition-colors outline-none hover:border-primary/40 hover:bg-muted/60 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <div className="flex min-w-0 items-center gap-2 text-xs">
          <code className="shrink-0 rounded bg-card px-1.5 py-0.5 font-semibold ring-1 ring-border">{ev.id}</code>
          {ev.service ? <span className="min-w-0 truncate font-mono text-muted-foreground">{ev.service}</span> : null}
          <ChevronRightIcon
            className="ml-auto size-3.5 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover/ev:opacity-100 group-focus-visible/ev:opacity-100"
            aria-hidden
          />
        </div>
        {ev.observed_at ? <p className="mt-1 text-xs text-muted-foreground tabular-nums">{formatDateTime(ev.observed_at)}</p> : null}
        <p className="mt-1.5 line-clamp-4 text-sm wrap-anywhere">{ev.text}</p>
        {ref ? <p className="mt-1 truncate font-mono text-xs text-muted-foreground">{ref}</p> : null}
      </button>
    </li>
  );
}

function refValue(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  return typeof v === "string" ? v : JSON.stringify(v, null, 2);
}

function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 wrap-anywhere">{children}</dd>
    </>
  );
}

/** Drawer phải: toàn bộ nội dung một evidence + tham chiếu tới dữ liệu gốc + giả thuyết đã loại có trích dẫn nó. */
function EvidenceDetail({ ev, ruledOut, onClose }: { ev: Evidence | null; ruledOut: RuledOut[]; onClose: () => void }) {
  const refs = ev ? Object.entries(ev.ref) : [];
  const citedBy = ev ? ruledOut.filter((r) => r.evidence_ids.includes(ev.id)) : [];
  return (
    <Sheet open={ev !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-lg">
        {ev ? (
          <>
            <SheetHeader className="border-b pr-12">
              <SheetTitle className="flex items-center gap-2">
                Evidence <span className="font-mono text-muted-foreground">{ev.id}</span>
              </SheetTitle>
              <SheetDescription>
                {EVIDENCE_SOURCE_LABEL[ev.source]}
                {ev.service ? <> · <span className="font-mono">{ev.service}</span></> : null}
              </SheetDescription>
            </SheetHeader>

            <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-3 gap-y-3 px-4 text-sm">
              <DetailRow label="Nguồn">{EVIDENCE_SOURCE_LABEL[ev.source]}</DetailRow>
              <DetailRow label="Service">
                {ev.service ? <span className="font-mono">{ev.service}</span> : <span className="text-muted-foreground">—</span>}
              </DetailRow>
              <DetailRow label="Thời điểm">
                {ev.observed_at ? (
                  <>
                    <span className="tabular-nums">{formatDateTime(ev.observed_at)}</span>
                    <div className="font-mono text-xs text-muted-foreground">{ev.observed_at}</div>
                  </>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </DetailRow>
            </dl>

            <section className="flex flex-col gap-2 px-4">
              <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Nội dung</h3>
              <p className="rounded-md border bg-muted/40 px-3 py-2 text-sm leading-relaxed whitespace-pre-wrap wrap-anywhere">
                {ev.text}
              </p>
            </section>

            <section className="flex flex-col gap-2 px-4">
              <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Tham chiếu dữ liệu gốc</h3>
              {refs.length ? (
                <dl className="divide-y rounded-md border text-sm">
                  {refs.map(([k, v]) => (
                    <div key={k} className="grid grid-cols-[7rem_minmax(0,1fr)] gap-3 px-3 py-2">
                      <dt className="font-mono text-xs text-muted-foreground">{k}</dt>
                      <dd className="min-w-0 font-mono text-xs whitespace-pre-wrap wrap-anywhere">{refValue(v)}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="text-sm text-muted-foreground">Không có tham chiếu.</p>
              )}
            </section>

            {citedBy.length ? (
              <section className="flex flex-col gap-2 px-4">
                <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Dùng để loại giả thuyết</h3>
                <ul className="space-y-1.5 text-sm">
                  {citedBy.map((r) => (
                    <li key={r.service} className="wrap-anywhere">
                      <span className="font-mono">{r.service}</span>: {r.reason}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            <p className="px-4 pb-6 text-xs text-muted-foreground">
              Evidence đã qua grounding check: ID và tham chiếu khớp với dữ liệu thật mà agent đọc được từ tool.
            </p>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

export function EvidenceGrid({ evidence, ruledOut = [] }: { evidence: Evidence[]; ruledOut?: RuledOut[] }) {
  const [selected, setSelected] = useState<Evidence | null>(null);
  const groups = SOURCES.map((s) => ({ source: s, items: evidence.filter((e) => e.source === s) })).filter((g) => g.items.length);
  if (!groups.length) {
    return <EmptyState icon={FileSearchIcon}>Chưa có evidence (chẩn đoán chưa chạy hoặc không tìm được bằng chứng).</EmptyState>;
  }
  return (
    <div className="space-y-3 p-4">
      <p className="text-xs text-muted-foreground">
        Mỗi evidence có ID để kiểm tra lại; evidence không có thật trong dữ liệu đã bị loại (grounding check). Bấm vào thẻ để xem chi
        tiết.
      </p>
      <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
        {groups.map((g) => (
          <section key={g.source} className="min-w-0">
            <SectionTitle>
              {EVIDENCE_SOURCE_LABEL[g.source]} ({g.items.length})
            </SectionTitle>
            <ul className="space-y-2">
              {g.items.map((ev) => (
                <EvidenceItem key={ev.id} ev={ev} onOpen={setSelected} />
              ))}
            </ul>
          </section>
        ))}
      </div>
      <EvidenceDetail ev={selected} ruledOut={ruledOut} onClose={() => setSelected(null)} />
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
