"use client";

// Tab "Tổng quan" của chế độ Chi tiết kỹ thuật (G5-22, G5-33): số liệu cho người điều tra, không cần LLM. Kết luận,
// đề xuất và nút quyết định nằm ở chế độ NicoSight (progress-panel.tsx); card Đề xuất đầy đủ ở tab "Đề xuất";
// nguyên nhân + đường lan truyền ở tab "Phân tích AI". Thứ tự:
//   1. Ảnh hưởng — golden signals của service đầu vào so với nền trước alert (GET /incidents/{id}/context)
//   2. Bằng chứng mạnh nhất (3) · 3. Vừa thay đổi gì · 4. Diễn biến (5 mốc cuối) · 5. Độ phủ dữ liệu · Thông tin incident
// Không có gì về chaos: backend đã lọc event Chaos Mesh. Thiếu dữ liệu thì nói thiếu, không đoán.
import {
  ActivityIcon,
  ArrowRightIcon,
  CheckCircle2Icon,
  ClockIcon,
  DatabaseIcon,
  FileSearchIcon,
  HistoryIcon,
  TriangleAlertIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { DateTime } from "@/components/date-time";
import { dateTimeTitle, formatDateTime, formatShortDateTime, relativeTime } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import type { ImpactSeries, ImpactSignal, IncidentContext, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { useNow } from "./hooks";
import { IncidentInfoCard } from "./incident-info";
import {
  CHANGE_LABEL,
  evidenceAnchor,
  formatSignal,
  SIGNAL_LABEL,
  SOURCE_LABEL,
  topEvidence,
} from "./overview";
import { evidenceDisplayText, evidenceKindLabel, incidentWindowStart, impactView } from "./readable";
import { EvidenceLinks, ImpactLinks } from "./source-links";
import { Sparkline } from "./sparkline";
import { buildTimeline } from "./timeline";

import type { DetailTab } from "./detail-view";

export type { DetailTab };

function Section({
  title,
  subtitle,
  icon: Icon,
  action,
  children,
  className,
}: {
  title: string;
  subtitle?: string;
  icon: typeof ActivityIcon;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("min-w-0 space-y-3", className)}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <Icon className="size-4 shrink-0 text-primary" aria-hidden />
          <span>{title}</span>
          {subtitle ? <span className="font-mono text-xs font-normal text-muted-foreground">· {subtitle}</span> : null}
        </h3>
        {action}
      </div>
      {children}
    </section>
  );
}

function MoreLink({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <Button variant="link" size="sm" className="h-auto p-0 text-xs" onClick={onClick}>
      {children}
      <ArrowRightIcon aria-hidden />
    </Button>
  );
}

const Muted = ({ children }: { children: ReactNode }) => (
  <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">{children}</p>
);

// ---------------- 2. Ảnh hưởng ----------------
/** Tooltip: vì sao card là service đầu vào, và tín hiệu đo gì (dễ nhầm với "trace có span lỗi" của bằng chứng). */
const ENTRY_HINT = "Service đầu vào (người dùng gọi trực tiếp): đo ảnh hưởng người dùng thấy, không phải service gây lỗi.";
const SIGNAL_HINT: Record<ImpactSignal, string> = {
  error_ratio: "Tỉ lệ request TỚI service này trả lỗi (span lỗi ở service nó gọi xuống không tính nếu request vẫn thành công).",
  latency_p99_seconds: "Latency p99 của request tới service này.",
  request_rate: "Số request mỗi giây tới service này.",
};

/**
 * Card golden signal (G6-17): incident đã đóng / đã về nền thì hiện "đỉnh X → giờ Y" và nhãn tách "trong sự cố" với
 * "giờ" (trước đây card đỏ "lệch rất mạnh" trong khi số lớn đã bình thường). "giờ" = điểm cuối cửa sổ (/context), ghi
 * rõ đo lúc nào. Link Prometheus / Grafana dùng đúng PromQL + cửa sổ backend đã đọc.
 */
function ImpactCard({ s, ctx, resolved }: { s: ImpactSeries; ctx: IncidentContext; resolved: boolean }) {
  const v = impactView(s, ctx.alert_time, resolved);
  const bad = s.level > 0;
  const critical = v.tone === "critical";
  const fmt = (x: number | null) => formatSignal(s.signal, x);
  const peakWord = v.direction === "down" ? "đáy" : "đỉnh";
  return (
    <div className={cn("flex flex-col rounded-lg border p-3.5", critical && "border-critical/40 bg-critical/5")}>
      <div className="flex items-start justify-between gap-2">
        <span className="flex flex-wrap items-baseline gap-1.5 pt-0.5">
          <span title={SIGNAL_HINT[s.signal]} className="cursor-help text-sm font-medium text-foreground underline decoration-dotted decoration-muted-foreground/60 underline-offset-2">
            {SIGNAL_LABEL[s.signal]}
          </span>
          <span className="cursor-help font-mono text-xs text-muted-foreground" title={ENTRY_HINT}>
            · {s.service}
          </span>
        </span>
        <ImpactLinks series={s} range={{ start: ctx.window_start, end: ctx.window_end }} className="-mt-1 -mr-1.5" />
      </div>
      {v.showPeakNow ? (
        <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums">
          <span className="text-xs font-normal text-muted-foreground">{peakWord} </span>
          <span className="text-critical" title={v.peakAt ? `lúc ${formatDateTime(v.peakAt)}` : undefined}>
            {fmt(v.peak)}
          </span>
          <span className="text-xs font-normal text-muted-foreground"> → giờ </span>
          <span className={v.back ? "text-success" : "text-critical"}>{fmt(v.last)}</span>
        </p>
      ) : (
        <p className={cn("mt-1.5 text-2xl font-bold tracking-tight tabular-nums", critical && "text-critical")}>{fmt(s.current)}</p>
      )}
      {/* Gọn (07/12): chỉ "nền X"; tỉ lệ so với nền, lúc đỉnh, lúc đo giá trị cuối nằm trong tooltip; chi tiết xem ở
          Prometheus / Grafana (icon góc phải). */}
      <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
        {s.baseline === null ? (
          "chưa đủ nền trước alert"
        ) : (
          <span
            className="cursor-help"
            title={[
              "Nền = median 30 phút trước alert",
              bad && v.ratioLabel ? v.ratioLabel : null,
              v.peakAt ? `${peakWord} ${fmt(v.peak)} lúc ${formatDateTime(v.peakAt)}` : null,
              v.lastAt ? `giá trị cuối đo lúc ${formatDateTime(v.lastAt)}` : null,
            ]
              .filter(Boolean)
              .join("\n")}
          >
            nền {fmt(s.baseline)}
          </span>
        )}
      </p>
      <Sparkline
        points={s.points}
        baseline={s.baseline}
        alertTime={ctx.alert_time}
        bad={critical}
        calm={s.signal === "request_rate"}
        format={(x) => formatSignal(s.signal, x)}
        label={`${SIGNAL_LABEL[s.signal]} ${s.service}: cuối cửa sổ ${fmt(s.current)}`}
        className="mt-auto pt-2"
      />
    </div>
  );
}

function Impact({
  ctx,
  error,
  loading,
  resolved,
}: {
  ctx: IncidentContext | null;
  error: ApiError | null;
  loading: boolean;
  resolved: boolean;
}) {
  if (!ctx) {
    return <Muted>{loading ? "Đang đọc golden signals…" : `Không đọc được bối cảnh${error ? `: ${error.message}` : ""}.`}</Muted>;
  }
  if (!ctx.impact.length) {
    const prom = ctx.coverage.find((c) => c.source === "prometheus");
    return <Muted>Không có golden signals của {ctx.impact_services.join(", ") || "service đầu vào"}{prom?.detail ? ` (${prom.detail})` : ""}.</Muted>;
  }
  return (
    <div className="grid gap-3 @2xl:grid-cols-3">
      {ctx.impact.map((s) => (
        <ImpactCard key={`${s.service}-${s.signal}`} s={s} ctx={ctx} resolved={resolved} />
      ))}
    </div>
  );
}

// ---------------- 4. Bằng chứng ----------------
function TopEvidence({ incident, windowStart }: { incident: IncidentDetail; windowStart: string | null }) {
  const items = topEvidence(incident.rca);
  if (!items.length) return <Muted>Chưa có bằng chứng.</Muted>;
  return (
    <ul className="space-y-2">
      {items.map((e) => (
        <li key={e.id} id={evidenceAnchor(e.id)} className="scroll-mt-24 rounded-lg border p-3 transition-shadow">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <code className="rounded bg-muted px-1.5 py-0.5 text-[11px] font-semibold text-foreground">{e.id}</code>
            <span>{evidenceKindLabel(e)}</span>
            {e.service ? <span className="font-mono">{e.service}</span> : null}
            {e.observed_at ? <DateTime iso={e.observed_at} className="tabular-nums" /> : null}
            {/* G6-17: link nguồn ngay trên dòng, không phải sang tab Bằng chứng */}
            <EvidenceLinks ev={e} windowStart={windowStart} className="ml-auto -my-1" />
          </div>
          <p className="mt-1.5 text-sm font-medium leading-relaxed text-foreground">{evidenceDisplayText(e.text)}</p>
        </li>
      ))}
    </ul>
  );
}

// ---------------- 5. Vừa thay đổi gì ----------------
const MAX_CHANGES = 8;

function Changes({ ctx, nowMs }: { ctx: IncidentContext | null; nowMs: number }) {
  if (!ctx) return <Muted>Chưa đọc được thay đổi gần đây.</Muted>;
  const k8sOk = ctx.coverage.filter((c) => c.source.startsWith("k8s")).every((c) => c.ok);
  if (!ctx.changes.length) {
    return (
      <p className="flex items-center gap-2 rounded-lg border p-3 text-sm">
        {k8sOk ? <CheckCircle2Icon className="size-4 text-success" aria-hidden /> : <TriangleAlertIcon className="size-4 text-warning" aria-hidden />}
        {k8sOk
          ? "Không có restart, OOM, K8s Warning, rollout hay đổi image trong cửa sổ."
          : "Không có thay đổi nào đọc được, nhưng một số nguồn K8s lỗi (xem Độ phủ dữ liệu)."}
      </p>
    );
  }
  return (
    <ul className="divide-y rounded-lg border text-sm">
      {ctx.changes.slice(0, MAX_CHANGES).map((c, i) => (
        <li key={`${c.object}-${c.kind}-${i}`} className="flex gap-3 px-3 py-2.5">
          {/* G6-17 (G): giờ tuyệt đối (xem lại incident cũ "15 giờ trước" vô ích); tương đối trong tooltip */}
          <span className="w-24 shrink-0 pt-0.5 text-xs text-muted-foreground tabular-nums" title={`${relativeTime(c.at, nowMs)} · ${dateTimeTitle(c.at)}`}>
            {formatShortDateTime(c.at)}
          </span>
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2">
              <Badge variant={c.kind === "oom_killed" || c.kind === "crash_loop" ? "destructive" : "secondary"}>{CHANGE_LABEL[c.kind]}</Badge>
              <span className="truncate font-mono text-sm font-medium text-foreground" title={c.object}>
                {c.object}
              </span>
              {c.count > 1 ? <span className="text-xs text-muted-foreground">×{c.count}</span> : null}
            </p>
            <p className="mt-1 text-xs leading-relaxed text-muted-foreground wrap-break-word">{c.message}</p>
          </div>
        </li>
      ))}
      {ctx.changes.length > MAX_CHANGES ? (
        <li className="px-3 py-2 text-xs text-muted-foreground">và {ctx.changes.length - MAX_CHANGES} thay đổi cũ hơn</li>
      ) : null}
    </ul>
  );
}

// ---------------- 6. Diễn biến ----------------
function RecentTimeline({ incident, nowMs }: { incident: IncidentDetail; nowMs: number }) {
  const rows = buildTimeline(incident).slice(-5);
  if (!rows.length) return <p className="rounded-lg border p-3 text-sm text-muted-foreground">Chưa có sự kiện.</p>;
  return (
    <ol className="divide-y rounded-lg border text-sm">
      {rows.map((r, i) => (
        <li key={`${r.at}-${i}`} className="flex items-baseline gap-3 px-3 py-2.5">
          <span className="w-24 shrink-0 text-xs text-muted-foreground tabular-nums" title={`${relativeTime(r.at, nowMs)} · ${dateTimeTitle(r.at)}`}>
            {formatShortDateTime(r.at)}
          </span>
          <div className="min-w-0">
            <span className="text-sm font-medium text-foreground">{r.label}</span>
            {r.description ? <span className="text-xs text-muted-foreground"> · {r.description}</span> : null}
          </div>
        </li>
      ))}
    </ol>
  );
}

// ---------------- 7. Độ phủ ----------------
function Coverage({ ctx, error }: { ctx: IncidentContext | null; error: ApiError | null }) {
  if (!ctx) {
    return (
      <p className="rounded-lg border p-3 text-sm text-muted-foreground">
        {error ? `Không đọc được bối cảnh: ${error.message}` : "Đang đọc…"}
      </p>
    );
  }
  return (
    <div className="space-y-2.5 rounded-lg border p-3">
      <p className="text-xs text-muted-foreground">
        Cửa sổ <DateTime iso={ctx.window_start} className="font-medium text-foreground tabular-nums" /> –{" "}
        <DateTime iso={ctx.window_end} className="font-medium text-foreground tabular-nums" /> · nền = 30 phút trước alert đầu tiên
      </p>
      <ul className="flex flex-wrap gap-1.5">
        {ctx.coverage.map((c) => (
          <li key={c.source}>
            <Badge variant={c.ok ? "secondary" : "destructive"} title={c.detail || undefined}>
              {c.ok ? <CheckCircle2Icon aria-hidden /> : <TriangleAlertIcon aria-hidden />}
              {SOURCE_LABEL[c.source]}
              {!c.ok ? ": lỗi" : ""}
            </Badge>
          </li>
        ))}
      </ul>
      {ctx.coverage
        .filter((c) => !c.ok || c.detail)
        .map((c) => (
          <p key={c.source} className="text-xs text-muted-foreground">
            {SOURCE_LABEL[c.source]}: {c.detail}
          </p>
        ))}
      {ctx.untraced.length ? (
        <p className="text-xs text-muted-foreground">
          Không có trace của chính service: <span className="font-mono">{ctx.untraced.join(", ")}</span> (chỉ thấy qua bên gọi).
        </p>
      ) : null}
    </div>
  );
}

export function OverviewPanel({
  incident,
  ctx,
  ctxError,
  ctxLoading,
  onTab,
}: {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  ctxLoading: boolean;
  onTab: (t: DetailTab) => void;
}) {
  const nowMs = useNow(30_000);
  return (
    <div className="space-y-6 p-4">
      <Section
        title="Ảnh hưởng người dùng"
        subtitle={ctx?.impact_services.length ? ctx.impact_services.join(", ") : undefined}
        icon={ActivityIcon}
      >
        <Impact ctx={ctx} error={ctxError} loading={ctxLoading} resolved={incident.status === "resolved"} />
      </Section>

      <div className="grid gap-6 @4xl:grid-cols-2">
        <Section title="Bằng chứng mạnh nhất" icon={FileSearchIcon} action={<MoreLink onClick={() => onTab("evidence")}>Tất cả</MoreLink>}>
          <TopEvidence incident={incident} windowStart={incidentWindowStart(incident, ctx)} />
        </Section>
        <Section title="Vừa thay đổi gì" icon={HistoryIcon}>
          <Changes ctx={ctx} nowMs={nowMs} />
        </Section>
      </div>

      <div className="grid gap-6 @4xl:grid-cols-2">
        <Section title="Diễn biến" icon={ClockIcon} action={<MoreLink onClick={() => onTab("timeline")}>Đầy đủ</MoreLink>}>
          <RecentTimeline incident={incident} nowMs={nowMs} />
        </Section>
        <Section title="Độ phủ dữ liệu" icon={DatabaseIcon}>
          <Coverage ctx={ctx} error={ctxError} />
        </Section>
      </div>

      <IncidentInfoCard incident={incident} className="@4xl:max-w-[calc(50%-0.75rem)]" />
    </div>
  );
}
