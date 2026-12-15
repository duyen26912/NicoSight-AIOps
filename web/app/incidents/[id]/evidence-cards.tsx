"use client";

// Khối dữ liệu đầu vào của màn chi tiết (MVP-12, wireframe 2.4): đường lan truyền, alert đã gom, evidence, timeline.
// Dạng nội dung tab (không bọc Card). Cùng phong cách tab Phân tích AI: p-4 · space-y-5 · SectionTitle in hoa ·
// khối viền bo góc (rounded-lg border) · header bảng nền xám nhạt.
import {
  ArrowRightIcon,
  ArrowUpRightIcon,
  BellIcon,
  BoxIcon,
  ChartColumnIcon,
  ChevronRightIcon,
  CameraIcon,
  CircleSlashIcon,
  ClockIcon,
  DatabaseIcon,
  FileSearchIcon,
  FileTextIcon,
  HistoryIcon,
  InfoIcon,
  LayersIcon,
  Link2Icon,
  NetworkIcon,
  ScrollTextIcon,
  SquareArrowOutUpRightIcon,
  TagIcon,
  TerminalIcon,
  WaypointsIcon,
  XIcon,
  type LucideIcon,
} from "lucide-react";
import Image from "next/image";
import { Fragment, useState, type ReactNode } from "react";

import { eventMeta } from "@/app/_dashboard/panels";
import { CommandBox } from "@/components/command-box";
import { DateTime } from "@/components/date-time";
import { ConfidenceBadge, SeverityBadge } from "@/components/incident-badges";
import { EVIDENCE_SOURCE_LABEL } from "@/components/incident-display";
import { IconTile, type Tone } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  alertGrafanaLink,
  alertmanagerLink,
  alertMatcher,
  alertPrometheusLink,
  alertRuleLink,
  errorTraceLinks,
  evidencePromQL,
  evidenceQuery,
  grafanaLink,
  isPodStatusEvidence,
  JAEGER_IN_MEMORY,
  jaegerLink,
  kubectlLogsCommand,
  kubectlPodCommands,
  prometheusLink,
  ruleExpr,
  type MonitoringUrls,
  type ToolLink,
} from "@/lib/monitoring-links";
import { useMonitoringUrls } from "@/lib/monitoring-settings";
import type { Alert, ChangeNote, Evidence, EvidenceSource, IncidentDetail, RuledOut } from "@/lib/types";
import { cn } from "@/lib/utils";

import { CHANGE_RELATION_LABEL, changesWithoutEvidence } from "./evidence-refs";
import { useNow } from "./hooks";
import { evidenceAnchor } from "./overview";
import { alertTiming, evidenceDisplayText, evidenceKindLabel, tidyNumbers } from "./readable";
import { logSnapshot, podSnapshot, SNAPSHOT_REF_KEYS } from "./snapshot";
import { ToolIconLink } from "./source-links";
import { buildTimeline, TIMELINE_CATEGORY_LABEL, type TimelineCategory, type TimelineRow } from "./timeline";

export function SectionTitle({ children, hint, icon: Icon }: { children: ReactNode; hint?: ReactNode; icon?: LucideIcon }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
        {Icon ? <Icon className="size-4 shrink-0 text-primary" aria-hidden /> : null}
        {children}
      </h3>
      {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

/** Topology rút gọn: đường lan truyền agent kết luận (root → … → service người dùng thấy lỗi). */
export function PropagationPath({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  const root = rca?.root_cause ?? null;
  const path = rca?.propagation_path.length ? rca.propagation_path : root ? [root] : incident.services;
  // G6-17 (B): cạnh Verifier bác (không có trong topology); đường lan truyền đi từ service lỗi tới service người dùng
  // thấy lỗi, nên cạnh a → b là lời gọi b gọi a (so cả hai chiều cho chắc).
  const bad = rca?.verification?.bad_edges ?? [];
  const isBad = (a: string, b: string) => bad.some((e) => (e.caller === b && e.callee === a) || (e.caller === a && e.callee === b));
  const rejected = rca?.propagation_path.length ? rca.propagation_path.some((s, i) => i > 0 && isBad(rca.propagation_path[i - 1], s)) : false;
  return (
    <section>
      <SectionTitle
        icon={WaypointsIcon}
        hint={
          rca?.propagation_path.length
            ? "Mũi tên chỉ hướng lỗi lan, từ service nghi lỗi tới service người dùng thấy lỗi."
            : "Chưa có đường lan truyền từ chẩn đoán; đang hiện các service có alert."
        }
      >
        {rejected ? "Đường lan truyền agent đề xuất (Verifier bác một phần)" : "Đường lan truyền"}
      </SectionTitle>
      {path.length ? (
        <ol className="flex flex-wrap items-center gap-2">
          {path.map((svc, i) => (
            <li key={`${svc}-${i}`} className="flex items-center gap-2">
              {i > 0 ? (
                isBad(path[i - 1], svc) ? (
                  <span className="inline-flex items-center gap-0.5 text-critical" title={`${svc} gọi ${path[i - 1]}: không có trong topology`}>
                    <ArrowRightIcon className="size-4" aria-label="lan tới (cạnh không có trong topology)" />
                    <XIcon className="size-3" aria-hidden />
                  </span>
                ) : (
                  <ArrowRightIcon className="size-4 text-muted-foreground" aria-label="lan tới" />
                )
              ) : null}
              <span
                className={cn(
                  "rounded-md border px-2.5 py-1 font-mono text-sm",
                  svc === root ? "border-critical/40 bg-critical/10 font-semibold text-critical" : "bg-card",
                )}
              >
                {svc}
                {svc === root ? <span className="ml-1.5 font-sans text-xs">(nghi lỗi)</span> : null}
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

/** Khung bảng giống TOP-5 NGHI PHẠM ở tab Phân tích AI. */
const TABLE_FRAME = "overflow-hidden rounded-lg border";
const HEAD = "text-xs text-muted-foreground";

// ---------------- Tab Alert: bảng ----------------
// G6-17: link đúng alert thay vì trang Alertmanager trơn. Alertmanager chỉ giữ alert đang firing (resolved bị xoá sau
// resolve_timeout) → resolved thì không có nút Alertmanager, trỏ sang lịch sử `ALERTS{…}` của Prometheus (còn giữ theo
// retention) + dashboard Grafana của service. Hàng mở rộng: đủ nhãn, độ trễ webhook, thời gian firing.

function AlertLinks({ alert, urls, nowMs }: { alert: Alert; urls: MonitoringUrls; nowMs: number }) {
  const am = alertmanagerLink(alert, urls);
  // G6-17: có generatorURL thì mở đúng biểu thức của rule (thấy giá trị so với ngưỡng), không thì lịch sử ALERTS
  const rule = alertRuleLink(alert, urls, nowMs);
  const prom = rule ?? alertPrometheusLink(alert, urls, nowMs);
  const graf = alertGrafanaLink(alert, urls, nowMs);
  return (
    <span className="inline-flex items-center justify-center">
      {am ? <ToolIconLink tool="alertmanager" link={am} what={`alert đang firing, lọc ${alertMatcher(alert)}`} /> : null}
      <ToolIconLink tool="prometheus" link={prom} what={rule ? "biểu thức của rule đã bắn alert" : `lịch sử firing ALERTS${alertMatcher(alert)}`} />
      {graf.deep ? <ToolIconLink tool="grafana" link={graf} what={`dashboard ${alert.service}`} /> : null}
    </span>
  );
}

function AlertDetailRow({ alert, nowMs, colSpan, urls }: { alert: Alert; nowMs: number; colSpan: number; urls: MonitoringUrls | null }) {
  const timing = alertTiming(alert, nowMs);
  const expr = ruleExpr(alert.generator_url);
  const labels = Object.entries(alert.labels ?? {}).sort(([a], [b]) => a.localeCompare(b));
  return (
    <TableRow className="bg-muted/30 hover:bg-muted/30">
      <TableCell colSpan={colSpan} className="px-3 py-3 whitespace-normal">
        <div className="grid gap-4 text-sm @2xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <dl className="space-y-1">
            <AlertFact label="Bắt đầu (starts_at)">
              <DateTime iso={alert.starts_at} className="tabular-nums" />
            </AlertFact>
            <AlertFact label="Backend nhận (webhook)">
              <DateTime iso={alert.received_at} className="tabular-nums" />
              {timing.delay ? <span className="text-xs font-normal text-muted-foreground"> · trễ {timing.delay}</span> : null}
            </AlertFact>
            <AlertFact label="Kết thúc (ends_at)">
              {alert.ends_at ? <DateTime iso={alert.ends_at} className="tabular-nums" /> : <span className="font-normal text-muted-foreground">còn firing</span>}
            </AlertFact>
            <AlertFact label="Thời gian firing">
              {timing.firing ? `${timing.firing}${timing.ongoing ? " (tới giờ)" : ""}` : "—"}
            </AlertFact>
            <AlertFact label="Fingerprint">
              <span className="font-mono text-xs font-normal text-muted-foreground">{alert.dedup_key || "—"}</span>
            </AlertFact>
            {expr ? (
              <AlertFact label="Biểu thức rule">
                <span className="font-mono text-xs font-normal break-all text-foreground">{expr}</span>
                {urls ? (
                  <a
                    href={alertPrometheusLink(alert, urls, nowMs).url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ml-1.5 text-xs font-medium text-link underline-offset-2 hover:underline"
                  >
                    lịch sử firing (ALERTS)
                  </a>
                ) : null}
              </AlertFact>
            ) : null}
            {alert.source === "alertmanager" && alert.status !== "firing" ? (
              <p className="flex items-start gap-1.5 pt-1.5 text-xs text-muted-foreground">
                <InfoIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                Đã resolved, Alertmanager không còn giữ alert này; lịch sử firing xem trên Prometheus (ALERTS).
              </p>
            ) : null}
          </dl>
          <div className="min-w-0">
            <p className="mb-1.5 text-xs font-semibold text-foreground">
              Nhãn <span className="font-normal text-muted-foreground">({labels.length})</span>
            </p>
            {labels.length ? (
              <ul className="flex flex-wrap gap-1.5">
                {labels.map(([k, v]) => (
                  <li key={k} className="max-w-full rounded-md border bg-card px-2 py-0.5 font-mono text-xs break-all">
                    <span className="font-normal text-muted-foreground">{k}=</span>
                    <span className="font-medium text-foreground">{v}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted-foreground">Không có nhãn.</p>
            )}
          </div>
        </div>
      </TableCell>
    </TableRow>
  );
}

function AlertFact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[11rem_minmax(0,1fr)] items-baseline gap-x-3 py-0.5">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-sm font-medium text-foreground wrap-break-word">{children}</dd>
    </div>
  );
}

export function AlertsTable({ alerts }: { alerts: Alert[] }) {
  const monitoring = useMonitoringUrls(); // URL công cụ lúc chạy (G4-23), null khi đang tải
  const nowMs = useNow(30_000);
  const [open, setOpen] = useState<Set<string>>(() => new Set());
  const sorted = [...alerts].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  if (!sorted.length) return <EmptyState icon={BellIcon}>Không có alert.</EmptyState>;
  const toggle = (id: string) =>
    setOpen((cur) => {
      const next = new Set(cur);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  return (
    <div className="space-y-5 p-4">
      <section>
        <SectionTitle icon={BellIcon} hint="Alert trùng (cùng fingerprint) không tạo dòng mới, cũ nhất xếp trước · bấm ▸ để xem nhãn và thời gian">
          Alert đã gom ({sorted.length})
        </SectionTitle>
        <div className={TABLE_FRAME}>
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/60 hover:bg-muted/60">
                <TableHead className={cn(HEAD, "w-8 pl-2")}>
                  <span className="sr-only">Mở rộng</span>
                </TableHead>
                <TableHead className={HEAD}>Alert</TableHead>
                <TableHead className={HEAD}>Service</TableHead>
                <TableHead className={HEAD}>Mức độ</TableHead>
                <TableHead className={HEAD}>Trạng thái</TableHead>
                <TableHead className={HEAD}>Nguồn</TableHead>
                <TableHead className={HEAD}>Bắt đầu</TableHead>
                <TableHead className={cn(HEAD, "w-28 pr-3 text-center")}>Chi tiết</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sorted.map((a) => {
                const expanded = open.has(a.id);
                return (
                  <Fragment key={a.id}>
                    <TableRow className="cursor-pointer" onClick={() => toggle(a.id)}>
                      <TableCell className="pl-2">
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          aria-expanded={expanded}
                          aria-label={`${expanded ? "Thu gọn" : "Mở"} chi tiết alert ${a.name}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            toggle(a.id);
                          }}
                        >
                          <ChevronRightIcon className={cn("transition-transform", expanded && "rotate-90")} aria-hidden />
                        </Button>
                      </TableCell>
                      <TableCell className="max-w-96 min-w-56 whitespace-normal">
                        <div className="text-sm font-semibold text-foreground wrap-break-word">{a.name}</div>
                        {a.summary ? (
                          <div className="mt-0.5 text-xs leading-relaxed wrap-break-word text-muted-foreground" title={a.summary}>
                            {tidyNumbers(a.summary)}
                          </div>
                        ) : null}
                      </TableCell>
                      <TableCell className="font-mono text-sm font-medium text-foreground">{a.service ?? "—"}</TableCell>
                      <TableCell>
                        <SeverityBadge severity={a.severity} />
                      </TableCell>
                      <TableCell>
                        <AlertState alert={a} />
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">{a.source}</TableCell>
                      <TableCell className="text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                        <DateTime iso={a.starts_at} />
                      </TableCell>
                      <TableCell className="pr-3 text-center">
                        {/* Chỉ alert của Alertmanager mới có link ra Prometheus / Alertmanager (PagerDuty / detector thì không) */}
                        {a.source === "alertmanager" && monitoring ? (
                          <AlertLinks alert={a} urls={monitoring.urls} nowMs={nowMs} />
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </TableCell>
                    </TableRow>
                    {expanded ? <AlertDetailRow alert={a} nowMs={nowMs} colSpan={8} urls={monitoring?.urls ?? null} /> : null}
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </section>
    </div>
  );
}

// ---------------- Tab Evidence: Metrics · Logs · Traces + drawer chi tiết ----------------

/** 3 cột cố định theo yêu cầu; evidence `topology` (nếu có) hiện ở nhóm riêng bên dưới để không bị mất. */
const MAIN_SOURCES: EvidenceSource[] = ["metrics", "logs", "traces"];

/** `ref` dạng [khoá, giá trị chữ], bỏ ô rỗng; `tool` rồi `query` luôn đứng đầu, metadata khác giữ thứ tự gốc. */
function refEntries(ref: Record<string, unknown>): [string, string][] {
  const rank = (k: string) => (k === "tool" ? 0 : k === "query" ? 1 : 2);
  return Object.entries(ref)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]): [string, string] => [k, typeof v === "string" ? v : JSON.stringify(v)])
    .sort((a, b) => rank(a[0]) - rank(b[0]));
}

/**
 * Card evidence — rộng 100% cột, cùng một khuôn cho mọi nguồn:
 *   [ID] [service …]                      ← ID luôn đủ; service dài cắt "…"
 *   🕒 timestamp
 *   mô tả đầy đủ, tự xuống dòng (word-wrap)
 *   tool=… · query=…  (metadata 1 dòng, cắt "…")   [Xem chi tiết ›]
 * Không có phần tử nào rộng hơn card (min-w-0 + truncate / wrap) → không sinh thanh cuộn ngang.
 * Bấm bất kỳ đâu trên card hoặc nút "Xem chi tiết" đều mở drawer; nút là điểm truy cập bằng bàn phím.
 */
function EvidenceCard({ ev, onOpen, note }: { ev: Evidence; onOpen: (ev: Evidence) => void; note?: ChangeNote }) {
  const meta = refEntries(ev.ref)
    .filter(([k]) => k !== "query" && !SNAPSHOT_REF_KEYS.has(k)) // PromQL dài, ảnh chụp: xem trong drawer
    .map(([k, v]) => `${k}=${v}`)
    .join(" · ");
  const kind = evidenceKindLabel(ev);
  return (
    <div role="listitem" id={evidenceAnchor(ev.id)} className="min-w-0 scroll-mt-24 rounded-lg transition-shadow">
      <div
        onClick={() => onOpen(ev)}
        className="group flex h-full w-full min-w-0 cursor-pointer flex-col gap-2 overflow-hidden rounded-lg border bg-card p-3 transition-colors hover:border-primary/40 hover:bg-accent/30"
      >
        <div className="flex w-full min-w-0 items-center gap-2 text-xs">
          <code className="shrink-0 rounded bg-muted px-1.5 py-0.5 font-semibold text-foreground">{ev.id}</code>
          <span className="min-w-0 truncate font-mono text-muted-foreground" title={ev.service ?? undefined}>
            {ev.service ?? "—"}
          </span>
          {/* G6-17: nhãn theo tool khi khác cột (alert / xếp hạng / gợi ý nằm trong Metrics, trạng thái pod trong Log) */}
          {kind !== EVIDENCE_SOURCE_LABEL[ev.source] ? (
            <span className="ml-auto shrink-0 rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground">{kind}</span>
          ) : null}
          {note ? <ChangeRelationBadge note={note} /> : null}
        </div>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ClockIcon className="size-3.5 shrink-0" aria-hidden />
          <DateTime iso={ev.observed_at} className="tabular-nums" />
        </p>
        <p className="text-sm leading-relaxed wrap-break-word whitespace-normal text-foreground">{evidenceDisplayText(ev.text)}</p>
        <div className="mt-auto flex w-full min-w-0 items-center gap-2 border-t pt-2">
          <span className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground" title={meta || undefined}>
            {meta || "Không có metadata"}
          </span>
          <Button
            variant="ghost"
            size="xs"
            className="shrink-0 text-primary"
            onClick={(e) => {
              e.stopPropagation();
              onOpen(ev);
            }}
            aria-label={`Xem chi tiết bằng chứng ${ev.id}`}
          >
            Xem chi tiết
            <ChevronRightIcon data-icon="inline-end" aria-hidden />
          </Button>
        </div>
      </div>
    </div>
  );
}

/**
 * Một cột (Metrics / Logs / Traces) dùng CSS subgrid: chiếm 1 hàng tiêu đề + `rows` hàng card của lưới cha, nên card
 * thứ i của 3 cột nằm CÙNG một hàng và cao bằng nhau (bằng card cao nhất hàng đó) — không còn ô nhỏ ô to.
 */
function EvidenceColumn({
  source,
  items,
  rows,
  onOpen,
}: {
  source: EvidenceSource;
  items: Evidence[];
  /** Số hàng card của cả lưới (= số evidence nhiều nhất trong 3 nguồn, tối thiểu 1). */
  rows: number;
  onOpen: (ev: Evidence) => void;
}) {
  return (
    <section role="list" className="grid min-w-0 grid-rows-subgrid" style={{ gridRow: `span ${rows + 1}` }}>
      <SectionTitle>
        {EVIDENCE_SOURCE_LABEL[source]} ({items.length})
      </SectionTitle>
      {items.length ? (
        items.map((ev) => <EvidenceCard key={ev.id} ev={ev} onOpen={onOpen} />)
      ) : (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">Không có bằng chứng {EVIDENCE_SOURCE_LABEL[source].toLowerCase()}.</p>
      )}
    </section>
  );
}

/** Quan hệ của thay đổi với kết luận (code phân loại, `rca.changes`) + agent có trích không. */
function ChangeRelationBadge({ note }: { note: ChangeNote }) {
  return (
    <span className="ml-auto shrink-0 rounded-md bg-muted px-1.5 py-0.5 text-muted-foreground">
      {CHANGE_RELATION_LABEL[note.relation]}
      {note.cited ? " · agent trích" : ""}
    </span>
  );
}

/** Thay đổi chỉ có trong `rca.changes` (không có evidence `changes` cùng id): card chỉ xem, giữ anchor cho chip c-N. */
function ChangeNoteCard({ note }: { note: ChangeNote }) {
  return (
    <div role="listitem" id={evidenceAnchor(note.evidence_id)} className="min-w-0 scroll-mt-24 rounded-lg transition-shadow">
      <div className="flex h-full w-full min-w-0 flex-col gap-2 overflow-hidden rounded-lg border bg-card p-3">
        <div className="flex w-full min-w-0 items-center gap-2 text-xs">
          <code className="shrink-0 rounded bg-muted px-1.5 py-0.5 font-semibold text-foreground">{note.evidence_id}</code>
          <span className="min-w-0 truncate font-mono text-muted-foreground">{note.service ?? "—"}</span>
          <ChangeRelationBadge note={note} />
        </div>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ClockIcon className="size-3.5 shrink-0" aria-hidden />
          <DateTime iso={note.at} className="tabular-nums" />
        </p>
        <p className="text-sm leading-relaxed wrap-break-word whitespace-normal text-foreground">{note.text || "—"}</p>
        {note.source ? <p className="mt-auto border-t pt-2 font-mono text-xs text-muted-foreground">source={note.source}</p> : null}
      </div>
    </div>
  );
}

/**
 * Nhóm "Thay đổi" (G6-17): evidence nguồn `changes` (trước đây được đếm ở badge tab nhưng không hiện) + thay đổi trong
 * `rca.changes` chưa thành evidence. Gồm cả thay đổi "không liên quan": đó là căn cứ để loại giả thuyết deploy / cấu hình.
 */
function ChangesColumn({ items, notes, onOpen }: { items: Evidence[]; notes: ChangeNote[]; onOpen: (ev: Evidence) => void }) {
  const noteOf = new Map(notes.map((n) => [n.evidence_id, n]));
  const extra = changesWithoutEvidence({ evidence: items, changes: notes });
  return (
    <section role="list" className="min-w-0 space-y-3">
      <SectionTitle hint="Deploy, đổi cấu hình, restart… trong cửa sổ chẩn đoán">
        {EVIDENCE_SOURCE_LABEL.changes} ({items.length + extra.length})
      </SectionTitle>
      <div className="grid grid-cols-1 gap-x-4 gap-y-3 @2xl:grid-cols-[repeat(3,minmax(0,1fr))]">
        {items.map((ev) => (
          <EvidenceCard key={ev.id} ev={ev} onOpen={onOpen} note={noteOf.get(ev.id)} />
        ))}
        {extra.map((n) => (
          <ChangeNoteCard key={n.evidence_id} note={n} />
        ))}
      </div>
    </section>
  );
}

// ---------------- Drawer chi tiết Evidence ----------------
// Theo mockup ui_ux_evidents.png: header (icon theo loại · "Evidence m-1" · mô tả · X) rồi 3 mục ngăn bằng đường kẻ:
//   ⓘ Thông tin Evidence — nhãn có icon · Nguồn (badge) · Service · Thời điểm · Mô tả (khối nền xám)
//   🔗 Tham chiếu dữ liệu — khung nền nhạt: >_ Tool · Query (PromQL / log query / Trace ID) trong vùng code + Copy
//   ↗ Mở công cụ giám sát — card công cụ đúng loại evidence: Metrics → Prometheus + Grafana ·
//                          Logs → lệnh kubectl logs + Copy (stack không có Loki; log đọc qua Kubernetes API) ·
//                          Traces → Jaeger UI (cạnh gọi: tìm theo caller) + Prometheus nếu có PromQL service graph
// URL công cụ lấy lúc chạy (lib/monitoring-settings, G4-23), không nướng lúc build.
// CỠ CHỮ ĐỒNG NHẤT: mọi nội dung 14px (text-sm); tiêu đề mục 16px; tiêu đề drawer 18px.
// Link chỉ dựng từ dữ liệu thật (lib/monitoring-links).

/** Icon phân biệt loại evidence ở header drawer. */
const SOURCE_ICON: Record<EvidenceSource, LucideIcon> = {
  metrics: ChartColumnIcon,
  logs: ScrollTextIcon,
  traces: WaypointsIcon,
  topology: NetworkIcon,
  changes: HistoryIcon,
};

/** Card bo 12px, viền nhẹ. */
const DRAWER_CARD = "rounded-[12px] border";
/**
 * Lề trong của khung Tham chiếu (viền 1px + p-3). Danh sách "Thông tin Evidence" dùng CÙNG lề (viền trong suốt + p-3)
 * để cột nhãn Nguồn / Service / Thời điểm / Mô tả thẳng hàng với Tool / PromQL Query.
 */
const REF_BOX_INSET = "p-3";

const strOf = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);

/** Một mục của drawer: tiêu đề có icon xanh (+ ghi chú phải), ngăn với mục sau bằng đường kẻ. */
function DrawerSection({
  icon: Icon,
  title,
  aside,
  children,
}: {
  icon: LucideIcon;
  title: string;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="space-y-2 border-b px-5 py-3 last:border-b-0">
      <div className="flex items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 text-base font-semibold text-foreground">
          <Icon className="size-4.5 text-primary" aria-hidden />
          {title}
        </h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

/** Dòng nhãn – giá trị: icon xám + nhãn (cột trái 8rem) · giá trị (cột phải). */
function InfoRow({ icon: Icon, label, children }: { icon: LucideIcon; label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_minmax(0,1fr)] items-start gap-x-3">
      <dt className="flex items-center gap-2 py-0.5 text-muted-foreground">
        <Icon className="size-4 shrink-0" aria-hidden />
        {label}
      </dt>
      <dd className="min-w-0 py-0.5 wrap-break-word whitespace-normal text-foreground">{children}</dd>
    </div>
  );
}

/** Khung "Tham chiếu dữ liệu": >_ Tool · Query gốc trong khung terminal (`CommandBox`) · metadata khác. */
function ReferenceBox({ ev }: { ev: Evidence }) {
  const tool = strOf(ev.ref.tool);
  const query = evidenceQuery(ev);
  const rest = refEntries(ev.ref).filter(([k]) => k !== "tool" && k !== query?.key && !SNAPSHOT_REF_KEYS.has(k));
  return (
    <div className={cn(DRAWER_CARD, REF_BOX_INSET, "space-y-2.5 bg-muted/30")}>
      <div className="grid grid-cols-[8rem_minmax(0,1fr)] items-center gap-x-3">
        <span className="flex items-center gap-2 text-muted-foreground">
          <TerminalIcon className="size-4 shrink-0" aria-hidden />
          Công cụ
        </span>
        <span className="min-w-0 font-mono break-all text-foreground">{tool ?? "—"}</span>
      </div>
      {/* Nhãn Query và vùng code cùng một hàng (cột trái nhãn, cột phải code + Copy), thẳng cột với dòng Tool. */}
      <div className="grid grid-cols-[8rem_minmax(0,1fr)] items-start gap-x-3">
        <span className="flex items-center gap-2 pt-2 text-muted-foreground">
          <DatabaseIcon className="size-4 shrink-0" aria-hidden />
          {query ? (query.label === "PromQL" ? "Truy vấn PromQL" : query.label) : "Truy vấn"}
        </span>
        {query ? (
          // Cùng khung terminal với lệnh shell (G5-36), không có dấu "$" vì là truy vấn; quá cao thì cuộn bên trong.
          <CommandBox command={query.value} shell={false} />
        ) : (
          // Không có query: một dòng gọn, cùng hàng nhãn (không dùng khối viền riêng để drawer không phải cuộn).
          <span className="pt-2 text-muted-foreground">Không có trong bằng chứng</span>
        )}
      </div>
      {/* Metadata khác (service, operation, pod…): cùng kiểu dòng nhãn – giá trị với "Tool", không bảng viền riêng. */}
      {rest.map(([k, v]) => (
        <div key={k} className="grid grid-cols-[8rem_minmax(0,1fr)] items-start gap-x-3">
          <span className="flex items-center gap-2 text-muted-foreground">
            <TagIcon className="size-4 shrink-0" aria-hidden />
            <span className="truncate font-mono">{k}</span>
          </span>
          <span className="min-w-0 font-mono break-all whitespace-pre-wrap text-foreground">{v}</span>
        </div>
      ))}
    </div>
  );
}

interface ToolSpec {
  name: string;
  description: string;
  /** Logo chính thức trong public/brand/tools (tải từ chính server của công cụ trong cụm). */
  logo?: string;
  cta: string;
  link: ToolLink;
}

const PROMETHEUS_LOGO = "/brand/tools/prometheus.svg";

function toolsFor(ev: Evidence, urls: MonitoringUrls): ToolSpec[] {
  if (ev.source === "metrics") {
    return [
      {
        name: "Prometheus",
        description: "Kiểm tra PromQL và dữ liệu metric gốc.",
        logo: PROMETHEUS_LOGO,
        cta: "Mở Prometheus",
        link: prometheusLink(ev, urls),
      },
      {
        name: "Grafana",
        description: "Theo dõi biểu đồ và xu hướng metric.",
        logo: "/brand/tools/grafana.svg",
        cta: "Mở Grafana",
        link: grafanaLink(ev, urls),
      },
    ];
  }
  if (ev.source === "traces") {
    const jaeger: ToolSpec = {
      name: "Jaeger UI",
      description: "Xem trace và span gốc của request.",
      logo: "/brand/tools/jaeger.svg",
      cta: "Mở Jaeger",
      link: jaegerLink(ev, urls),
    };
    // Cạnh gọi từ service graph: số liệu gốc là metric Prometheus, mở được đúng PromQL đã chạy.
    if (!evidencePromQL(ev)) return [jaeger];
    return [
      jaeger,
      {
        name: "Prometheus",
        description: "Kiểm tra PromQL service graph của cạnh gọi.",
        logo: PROMETHEUS_LOGO,
        cta: "Mở Prometheus",
        link: prometheusLink(ev, urls),
      },
    ];
  }
  return []; // Logs: không có công cụ web (xem LogsCommand)
}

/** Card công cụ: logo · tên · mô tả · ghi chú deeplink · nút rộng hết card (nền xanh nhạt, chữ xanh, ↗). */
function ToolCard({ tool, wide = false }: { tool: ToolSpec; wide?: boolean }) {
  const { link } = tool;
  const notice = link.notice ? (
    <p className={cn("flex items-start gap-1.5", link.deep ? "text-muted-foreground" : "text-warning")}>
      <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>{link.notice}</span>
    </p>
  ) : null;
  const button = (
    <a
      href={link.url}
      target="_blank"
      rel="noopener noreferrer"
      title={link.deep ? `Đã truyền: ${link.passed.join(", ")}` : link.url}
      className={cn(
        buttonVariants({ variant: "secondary" }),
        "bg-primary/10 text-sm font-medium text-primary hover:bg-primary/15",
        wide ? "shrink-0 px-4" : "mt-auto w-full",
      )}
    >
      {tool.cta}
      <ArrowUpRightIcon data-icon="inline-end" aria-hidden />
    </a>
  );
  const logo = tool.logo ? (
    <Image src={tool.logo} alt={`Logo ${tool.name}`} width={40} height={40} unoptimized className="size-10 shrink-0" />
  ) : (
    <IconTile icon={WaypointsIcon} tone="primary" className="size-10" />
  );

  // Chỉ một công cụ (vd. Jaeger cho Traces): card nằm ngang toàn chiều rộng — logo · tên/mô tả/ghi chú · nút bên
  // phải — thấp hơn card dọc, để drawer không phải cuộn.
  if (wide) {
    return (
      <div className={cn(DRAWER_CARD, "flex min-w-0 items-center gap-3 bg-card p-3")}>
        {logo}
        <div className="min-w-0 flex-1 space-y-0.5">
          <p>
            <span className="font-semibold text-foreground">{tool.name}</span>
            <span className="text-muted-foreground"> · {tool.description}</span>
          </p>
          {notice}
        </div>
        {button}
      </div>
    );
  }

  return (
    <div className={cn(DRAWER_CARD, "flex min-w-0 flex-col gap-2.5 bg-card p-3")}>
      <div className="flex min-w-0 items-start gap-3">
        {logo}
        <div className="min-w-0">
          <p className="font-semibold text-foreground">{tool.name}</p>
          <p className="text-muted-foreground">{tool.description}</p>
        </div>
      </div>
      {notice}
      {button}
    </div>
  );
}

/**
 * Logs: stack không có Loki, log đọc qua Kubernetes API → không có công cụ web để mở. Dòng log lỗi đã có trong Mô tả;
 * ở đây đưa lệnh `kubectl logs` đúng pod + khung giờ để SRE xem log gốc.
 */
function LogsCommand({ ev, namespace, windowStart }: { ev: Evidence; namespace: string | null; windowStart: string | null }) {
  const command = kubectlLogsCommand(ev, namespace, windowStart);
  return (
    <DrawerSection icon={TerminalIcon} title="Xem log gốc">
      <p className="text-muted-foreground">
        Hệ thống đọc log qua Kubernetes API (không có Loki). Dòng log lỗi tiêu biểu nằm ở phần Mô tả; chạy lệnh dưới đây
        (cần quyền đọc log của namespace) để xem đầy đủ.
      </p>
      {command ? (
        // Cùng khung lệnh kiểu terminal với "Đề xuất khắc phục" (G5-36).
        <CommandBox command={command} />
      ) : (
        <p className="text-warning">Bằng chứng không gắn pod / service hoặc chưa biết namespace, nên không dựng được lệnh.</p>
      )}
      {command && !ev.observed_at ? (
        <p className="flex items-start gap-1.5 text-muted-foreground">
          <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          {windowStart
            ? "Bằng chứng không ghi thời điểm (log đọc theo số dòng cuối), nên lệnh đọc từ đầu cửa sổ incident (30 phút trước alert đầu tiên)."
            : "Bằng chứng không ghi thời điểm và chưa biết cửa sổ incident, nên lệnh đọc 1 giờ gần nhất tính từ lúc chạy."}
        </p>
      ) : null}
      {command ? <PodGoneNote /> : null}
    </DrawerSection>
  );
}

/** Pod trong bằng chứng thường đã bị thay sau restart / rollout (vd. chính đề xuất rollout_restart). */
function PodGoneNote() {
  return (
    <p className="flex items-start gap-1.5 text-muted-foreground">
      <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      Pod có thể không còn (bị thay sau restart / rollout), khi đó kubectl báo NotFound; event của K8s cũng chỉ giữ khoảng 1
      giờ.
    </p>
  );
}

/**
 * Bằng chứng trạng thái pod (`k8s.pods`, G6-17): không phải log → `kubectl describe pod` + event của đúng pod thay cho
 * `kubectl logs`.
 */
function PodCommands({ ev, namespace }: { ev: Evidence; namespace: string | null }) {
  const command = kubectlPodCommands(ev, namespace);
  return (
    <DrawerSection icon={TerminalIcon} title="Xem trạng thái pod gốc">
      <p className="text-muted-foreground">
        Bằng chứng này là trạng thái pod đọc qua Kubernetes API (ready, restart, lý do container kết thúc), không phải dòng
        log. Chạy lệnh dưới đây (cần quyền đọc pod / event của namespace) để kiểm lại.
      </p>
      {command ? (
        <CommandBox command={command} />
      ) : (
        <p className="text-warning">Bằng chứng không gắn tên pod hoặc chưa biết namespace, nên không dựng được lệnh.</p>
      )}
      <PodGoneNote />
    </DrawerSection>
  );
}

/** Traces: mỗi trace lỗi (`ref.error_trace_ids`) một link riêng + nhắc Jaeger in-memory. */
function TraceExtras({ ev, urls }: { ev: Evidence; urls: MonitoringUrls }) {
  const errors = errorTraceLinks(ev, urls);
  return (
    <div className="space-y-2">
      {errors.length ? (
        <div>
          <p className="mb-1 text-muted-foreground">Trace có span lỗi ({errors.length})</p>
          <ul className="flex flex-wrap gap-1.5">
            {errors.map((t) => (
              <li key={t.id}>
                <a
                  href={t.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={`Mở trace ${t.id} trên Jaeger (tab mới)`}
                  className="inline-flex items-center gap-1 rounded-md border bg-card px-2 py-0.5 font-mono text-xs text-link hover:bg-accent"
                >
                  {t.id.slice(0, 12)}…
                  <ArrowUpRightIcon className="size-3.5" aria-hidden />
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <p className="flex items-start gap-1.5 text-muted-foreground">
        <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
        {JAEGER_IN_MEMORY}
      </p>
    </div>
  );
}

/** "Mở công cụ giám sát": chỉ công cụ đúng loại evidence; card bằng nhau (2 cột), màn hẹp xếp dọc. */
function MonitoringTools({ ev, windowStart }: { ev: Evidence; windowStart: string | null }) {
  const monitoring = useMonitoringUrls();
  if (ev.source === "logs" && isPodStatusEvidence(ev)) return <PodCommands ev={ev} namespace={monitoring?.namespace ?? null} />;
  if (ev.source === "logs") return <LogsCommand ev={ev} namespace={monitoring?.namespace ?? null} windowStart={windowStart} />;
  const aside = (
    <span className="flex items-center gap-1 text-muted-foreground">
      Mở trong tab mới
      <ArrowUpRightIcon className="size-4" aria-hidden />
    </span>
  );
  if (ev.source === "topology") return null;
  if (!monitoring) {
    return (
      <DrawerSection icon={SquareArrowOutUpRightIcon} title="Mở công cụ giám sát">
        <p className="text-muted-foreground">Đang tải địa chỉ công cụ giám sát…</p>
      </DrawerSection>
    );
  }
  const tools = toolsFor(ev, monitoring.urls);
  if (!tools.length) return null;
  return (
    <DrawerSection icon={SquareArrowOutUpRightIcon} title="Mở công cụ giám sát" aside={aside}>
      {tools.length === 1 ? (
        <ToolCard tool={tools[0]} wide />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {tools.map((t) => (
            <ToolCard key={t.name} tool={t} />
          ))}
        </div>
      )}
      {ev.source === "traces" ? <TraceExtras ev={ev} urls={monitoring.urls} /> : null}
    </DrawerSection>
  );
}

/**
 * G6-17 (F): ảnh chụp lưu lúc chẩn đoán (trạng thái pod, các dòng log lỗi nguyên văn). Pod thường đã bị xoá / thay khi
 * xem lại, nên đây là bản kiểm chứng được; lệnh kubectl bên dưới chỉ đúng khi pod còn.
 */
function SnapshotSection({ ev }: { ev: Evidence }) {
  const pod = podSnapshot(ev);
  const logs = logSnapshot(ev);
  if (!pod && !logs) return null;
  return (
    <DrawerSection icon={CameraIcon} title="Ảnh chụp lúc chẩn đoán">
      {pod ? (
        <dl className="space-y-1">
          <InfoRow icon={BoxIcon} label="Trạng thái">
            {[pod.phase, pod.ready === null ? null : pod.ready ? "ready" : "KHÔNG ready", pod.waiting_reason ? `đang ${pod.waiting_reason}` : null]
              .filter(Boolean)
              .join(" · ") || "—"}
          </InfoRow>
          <InfoRow icon={HistoryIcon} label="Restart">
            {pod.restarts ?? "—"}
            <span className="text-muted-foreground"> (tích luỹ cả đời pod)</span>
          </InfoRow>
          {pod.last_terminated_reason ? (
            <InfoRow icon={CircleSlashIcon} label="Kết thúc gần nhất">
              {pod.last_terminated_reason}
              {pod.last_terminated_at ? (
                <>
                  {" "}
                  lúc <DateTime iso={pod.last_terminated_at} />
                </>
              ) : null}
            </InfoRow>
          ) : null}
          <InfoRow icon={ClockIcon} label="Pod tạo lúc">
            {pod.created_at ? <DateTime iso={pod.created_at} /> : "—"}
            {pod.started_at ? (
              <span className="text-muted-foreground">
                {" "}
                · container chạy từ <DateTime iso={pod.started_at} />
              </span>
            ) : null}
          </InfoRow>
        </dl>
      ) : null}
      {logs ? (
        <div className="space-y-1.5">
          <p className="text-xs text-muted-foreground">
            {logs.lines.length} dòng lỗi mới nhất
            {logs.scanned !== null ? <> trong {logs.scanned} dòng đã đọc (tail mỗi pod)</> : null}
            {logs.since ? (
              <>
                , từ <DateTime iso={logs.since} />
              </>
            ) : null}
          </p>
          <ol className="max-h-72 space-y-1 overflow-auto rounded-lg bg-muted/60 p-2 font-mono text-xs">
            {logs.lines.map((l, i) => (
              <li key={i} className="wrap-anywhere">
                <span className="text-muted-foreground">
                  {l.at ? <DateTime iso={l.at} /> : "?"} · {l.pod}
                  {l.previous ? " · container trước restart" : ""}
                </span>
                <br />
                {l.line}
              </li>
            ))}
          </ol>
        </div>
      ) : null}
    </DrawerSection>
  );
}

/** Drawer bên phải (shadcn Sheet: overlay mờ phía sau, nút X góc phải có sẵn). */
function EvidenceDrawer({
  ev,
  ruledOut,
  windowStart,
  onClose,
}: {
  ev: Evidence | null;
  ruledOut: RuledOut[];
  windowStart: string | null;
  onClose: () => void;
}) {
  const SourceIcon = ev ? SOURCE_ICON[ev.source] : ChartColumnIcon;
  // Giả thuyết đã loại có trích dẫn evidence này (rca.ruled_out[].evidence_ids) — dữ liệu thật, không suy đoán.
  const citedBy = ev ? ruledOut.filter((r) => r.evidence_ids.includes(ev.id)) : [];
  return (
    <Sheet open={ev !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full gap-0 overflow-y-auto text-sm data-[side=right]:w-full data-[side=right]:rounded-l-xl data-[side=right]:sm:w-[85vw] data-[side=right]:sm:max-w-none data-[side=right]:lg:w-[48vw]">
        {ev ? (
          <>
            <SheetHeader className="border-b px-5 py-3 pr-12">
              <div className="flex items-center gap-3">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary" aria-hidden>
                  <SourceIcon className="size-5" />
                </span>
                <div className="flex min-w-0 flex-col gap-(--title-gap)">
                  <SheetTitle className="text-lg font-semibold">
                    Bằng chứng <span className="font-mono text-primary">{ev.id}</span>
                  </SheetTitle>
                  <SheetDescription className="text-sm">Quan sát do tool chỉ đọc sinh ra, đã qua grounding check.</SheetDescription>
                </div>
              </div>
            </SheetHeader>

            <DrawerSection icon={InfoIcon} title="Thông tin bằng chứng">
              {/* Viền trong suốt + cùng lề với khung Tham chiếu → nhãn thẳng cột với "Tool" / "PromQL Query". */}
              <dl className={cn("space-y-1.5 rounded-[12px] border border-transparent", REF_BOX_INSET, "py-0")}>
                <InfoRow icon={BoxIcon} label="Nguồn">
                  <Badge className="h-6 rounded-md bg-primary/10 px-2.5 text-sm font-medium text-primary">
                    {evidenceKindLabel(ev)}
                  </Badge>
                  {evidenceKindLabel(ev) !== EVIDENCE_SOURCE_LABEL[ev.source] ? (
                    <span className="ml-2 text-muted-foreground">nhóm {EVIDENCE_SOURCE_LABEL[ev.source]}</span>
                  ) : null}
                </InfoRow>
                <InfoRow icon={LayersIcon} label="Service">
                  <span className="font-mono font-medium">{ev.service ?? "—"}</span>
                </InfoRow>
                <InfoRow icon={ClockIcon} label="Thời điểm">
                  <DateTime iso={ev.observed_at} className="tabular-nums" />
                </InfoRow>
                <InfoRow icon={FileTextIcon} label="Mô tả">
                  <span className="block rounded-lg bg-muted/60 px-2.5 py-1.5 leading-relaxed">{evidenceDisplayText(ev.text)}</span>
                </InfoRow>
              </dl>
            </DrawerSection>

            <DrawerSection icon={Link2Icon} title="Tham chiếu dữ liệu">
              <ReferenceBox ev={ev} />
            </DrawerSection>

            <SnapshotSection ev={ev} />

            {citedBy.length ? (
              <DrawerSection icon={CircleSlashIcon} title="Dùng để loại giả thuyết">
                <ul className="space-y-1.5">
                  {citedBy.map((r) => (
                    <li key={r.service} className="wrap-anywhere">
                      <span className="font-mono font-medium">{r.service}</span>: {r.reason}
                    </li>
                  ))}
                </ul>
              </DrawerSection>
            ) : null}

            <MonitoringTools ev={ev} windowStart={windowStart} />
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

export function EvidenceGrid({
  evidence,
  ruledOut = [],
  changes = [],
  windowStart = null,
}: {
  evidence: Evidence[];
  ruledOut?: RuledOut[];
  changes?: ChangeNote[];
  /** Đầu cửa sổ incident: lệnh kubectl logs cho bằng chứng không có giờ (G6-17). */
  windowStart?: string | null;
}) {
  const [selected, setSelected] = useState<Evidence | null>(null);
  if (!evidence.length && !changes.length) {
    return <EmptyState icon={FileSearchIcon}>Chưa có bằng chứng (chẩn đoán chưa chạy hoặc không tìm được bằng chứng).</EmptyState>;
  }
  const bySource = (s: EvidenceSource) => evidence.filter((e) => e.source === s);
  const topology = bySource("topology");
  const changed = bySource("changes");
  const rows = Math.max(1, ...MAIN_SOURCES.map((s) => bySource(s).length));
  // 3 cột BẰNG NHAU (repeat(3, minmax(0, 1fr)) = 33,33% mỗi cột, không cột nào giãn theo nội dung);
  // Theo bề rộng card Tabs (@container), không theo màn hình. overflow-x-hidden: chặn cuộn ngang do nội dung dài.
  return (
    <div className="space-y-5 overflow-x-hidden p-4">
      <div className="space-y-1">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <FileSearchIcon className="size-4 shrink-0 text-primary" aria-hidden />
          Bằng chứng thu thập ({evidence.length})
        </h3>
        <p className="text-xs leading-relaxed text-muted-foreground">
          Mỗi bằng chứng có ID để kiểm tra lại; bằng chứng không có thật trong dữ liệu đã bị loại (grounding check). Bấm vào một
          bằng chứng để xem chi tiết.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-x-4 gap-y-3 @2xl:grid-cols-[repeat(3,minmax(0,1fr))]">
        {MAIN_SOURCES.map((s) => (
          <EvidenceColumn key={s} source={s} items={bySource(s)} rows={rows} onOpen={setSelected} />
        ))}
      </div>
      {topology.length ? (
        <div className="grid grid-cols-1 gap-x-4 gap-y-3 @2xl:grid-cols-[repeat(3,minmax(0,1fr))]">
          <EvidenceColumn source="topology" items={topology} rows={topology.length} onOpen={setSelected} />
        </div>
      ) : null}
      {changed.length || changes.length ? <ChangesColumn items={changed} notes={changes} onOpen={setSelected} /> : null}
      <EvidenceDrawer ev={selected} ruledOut={ruledOut} windowStart={windowStart} onClose={() => setSelected(null)} />
    </div>
  );
}

// ---------------- Tab Timeline: timeline dọc theo thời gian ----------------

/** Màu theo nhóm sự kiện (Alert · AI Diagnosis · Approval · System) — dùng cho icon trên trục và badge loại. */
const CATEGORY_TONE: Record<TimelineCategory, Tone> = {
  alert: "high",
  diagnosis: "progress",
  approval: "primary",
  system: "neutral",
};
const CATEGORY_BADGE: Record<TimelineCategory, string> = {
  alert: "bg-high/10 text-high",
  diagnosis: "bg-progress/10 text-progress",
  approval: "bg-primary/10 text-primary",
  system: "bg-muted text-muted-foreground",
};

/** Một mục ở hàng cuối của card: nhãn xám + giá trị. */
function MetaItem({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5">
      <span className="text-muted-foreground">{label}:</span>
      <span className="min-w-0 font-medium wrap-break-word text-foreground">{children}</span>
    </span>
  );
}

/**
 * Hàng cuối của card — chỉ dữ liệu có thật: Actor (hoặc Nguồn với sự kiện alert / incident detected) ·
 * service + trạng thái của alert (tra theo alert_id) · confidence của kết luận (sự kiện Diagnosis completed).
 */
function TimelineMeta({ row, incident }: { row: TimelineRow; incident: IncidentDetail }) {
  const alert = row.alertId ? incident.alerts.find((a) => a.id === row.alertId) : undefined;
  const isSource = row.category === "alert" || row.kind === "incident_opened";
  const items: ReactNode[] = [];
  if (row.actor) {
    items.push(
      <MetaItem key="actor" label={isSource ? "Nguồn" : "Người thực hiện"}>
        <span className="font-mono">{row.actor}</span>
      </MetaItem>,
    );
  }
  if (alert?.service) {
    items.push(
      <MetaItem key="service" label="Service">
        <span className="font-mono">{alert.service}</span>
      </MetaItem>,
    );
  }
  if (alert) {
    items.push(
      <MetaItem key="state" label="Trạng thái">
        <AlertState alert={alert} />
      </MetaItem>,
    );
  }
  if (row.kind === "rca_completed" && incident.rca) {
    items.push(
      <MetaItem key="conf" label="Độ tin cậy">
        <ConfidenceBadge confidence={incident.rca.confidence} />
      </MetaItem>,
    );
  }
  if (!items.length) return null;
  return <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t bg-muted/30 px-3 py-1.5 text-xs">{items}</div>;
}

/**
 * Timeline dọc, cũ → mới, tận dụng hết chiều rộng: cột thời gian cố định 120px · icon trên trục dọc (màu theo nhóm) ·
 * card chiếm phần còn lại. Card: [tên sự kiện · badge loại] / mô tả / ─ divider ─ / actor · nguồn · trạng thái.
 * CHỈ các sự kiện backend có trong `incident.timeline` (xem ./timeline.ts) — không tạo sự kiện giả.
 */
export function TimelineList({ incident }: { incident: IncidentDetail }) {
  const rows = buildTimeline(incident);
  if (!rows.length) return <EmptyState icon={HistoryIcon}>Chưa có sự kiện nào.</EmptyState>;
  return (
    <div className="space-y-5 overflow-x-hidden p-4">
      <section>
        <SectionTitle icon={HistoryIcon} hint="Theo thời gian · cũ nhất trước">Timeline ({rows.length})</SectionTitle>
        {/* Trục dọc liền: cột thời gian 7.5rem (120px) + gap 0.75rem + nửa icon 1rem → tâm 9.25rem. */}
        <ol className="relative space-y-2 before:absolute before:top-4 before:bottom-4 before:left-[9.25rem] before:w-px before:bg-border">
          {rows.map((r, i) => {
            const { icon } = eventMeta(r.kind);
            return (
              <li key={`${r.at}-${i}`} className="relative grid grid-cols-[7.5rem_2rem_minmax(0,1fr)] items-start gap-x-3">
                <DateTime iso={r.at} className="pt-2.5 text-right text-xs text-muted-foreground tabular-nums" />
                <IconTile
                  icon={icon}
                  tone={CATEGORY_TONE[r.category]}
                  className="relative z-10 mt-1 size-8 rounded-full ring-4 ring-card [&_svg]:size-4"
                />
                <article className="min-w-0 overflow-hidden rounded-lg border bg-card">
                  <div className="flex items-start justify-between gap-3 px-3 pt-2.5">
                    <h4 className="min-w-0 text-sm font-semibold wrap-break-word text-foreground" title={r.kind}>
                      {r.label}
                    </h4>
                    <Badge className={cn("shrink-0 rounded-md font-medium", CATEGORY_BADGE[r.category])}>
                      {TIMELINE_CATEGORY_LABEL[r.category]}
                    </Badge>
                  </div>
                  <p className="px-3 pt-1 pb-2.5 text-xs leading-relaxed wrap-break-word text-muted-foreground">
                    {r.description ?? "—"}
                  </p>
                  <TimelineMeta row={r} incident={incident} />
                </article>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
