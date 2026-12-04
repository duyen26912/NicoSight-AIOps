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

import {
  EVIDENCE_SOURCE_LABEL,
  formatDateTime,
  relativeTime,
} from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import type { IncidentContext, IncidentDetail } from "@/lib/types";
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
import { Sparkline } from "./sparkline";
import { buildTimeline } from "./timeline";

import type { DetailTab } from "./detail-view";

export type { DetailTab };

function Section({
  title,
  icon: Icon,
  action,
  children,
  className,
}: {
  title: string;
  icon: typeof ActivityIcon;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("min-w-0 space-y-2.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Icon className="size-4 text-primary" aria-hidden />
          {title}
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
function Impact({ ctx, error, loading }: { ctx: IncidentContext | null; error: ApiError | null; loading: boolean }) {
  if (!ctx) {
    return <Muted>{loading ? "Đang đọc golden signals…" : `Không đọc được bối cảnh${error ? `: ${error.message}` : ""}.`}</Muted>;
  }
  if (!ctx.impact.length) {
    const prom = ctx.coverage.find((c) => c.source === "prometheus");
    return <Muted>Không có golden signals của {ctx.impact_services.join(", ") || "service đầu vào"}{prom?.detail ? ` (${prom.detail})` : ""}.</Muted>;
  }
  return (
    <div className="grid gap-3 @2xl:grid-cols-3">
      {ctx.impact.map((s) => {
        const bad = s.level > 0;
        return (
          <div key={`${s.service}-${s.signal}`} className={cn("rounded-lg border p-3", bad && "border-critical/40 bg-critical/5")}>
            <p className="flex items-baseline justify-between gap-2 text-xs text-muted-foreground">
              <span>
                {SIGNAL_LABEL[s.signal]} · <span className="font-mono">{s.service}</span>
              </span>
              {s.level === 2 ? <span className="font-medium text-critical">lệch rất mạnh</span> : s.level === 1 ? <span className="font-medium text-critical">lệch</span> : null}
            </p>
            <p className={cn("mt-1 text-xl font-semibold tabular-nums", bad && "text-critical")}>{formatSignal(s.signal, s.current)}</p>
            <p className="text-xs text-muted-foreground tabular-nums">
              {s.baseline === null ? "chưa đủ nền trước alert" : `nền ${formatSignal(s.signal, s.baseline)}`}
              {s.ratio !== null && bad ? ` · TB sau alert ×${s.ratio}` : ""}
            </p>
            <Sparkline
              points={s.points}
              baseline={s.baseline}
              alertTime={ctx.alert_time}
              bad={bad}
              label={`${SIGNAL_LABEL[s.signal]} ${s.service}: hiện ${formatSignal(s.signal, s.current)}`}
              className="mt-2"
            />
          </div>
        );
      })}
    </div>
  );
}

// ---------------- 4. Bằng chứng ----------------
function TopEvidence({ incident }: { incident: IncidentDetail }) {
  const items = topEvidence(incident.rca);
  if (!items.length) return <Muted>Chưa có bằng chứng.</Muted>;
  return (
    <ul className="space-y-2">
      {items.map((e) => (
        <li key={e.id} id={evidenceAnchor(e.id)} className="scroll-mt-24 rounded-lg border p-2.5 text-sm transition-shadow">
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <code className="rounded bg-muted px-1.5 py-0.5 font-semibold text-foreground">{e.id}</code>
            {EVIDENCE_SOURCE_LABEL[e.source]}
            {e.service ? <span className="font-mono">{e.service}</span> : null}
            {e.observed_at ? <span className="tabular-nums">{formatDateTime(e.observed_at)}</span> : null}
          </p>
          <p className="mt-1 leading-relaxed">{e.text}</p>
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
        <li key={`${c.object}-${c.kind}-${i}`} className="flex gap-3 px-3 py-2">
          <span className="w-24 shrink-0 text-xs text-muted-foreground tabular-nums" title={formatDateTime(c.at)}>
            {relativeTime(c.at, nowMs)}
          </span>
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2">
              <Badge variant={c.kind === "oom_killed" || c.kind === "crash_loop" ? "destructive" : "secondary"}>{CHANGE_LABEL[c.kind]}</Badge>
              <span className="truncate font-mono text-xs" title={c.object}>
                {c.object}
              </span>
              {c.count > 1 ? <span className="text-xs text-muted-foreground">×{c.count}</span> : null}
            </p>
            <p className="mt-0.5 text-muted-foreground wrap-break-word">{c.message}</p>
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
  if (!rows.length) return <Muted>Chưa có sự kiện.</Muted>;
  return (
    <ol className="space-y-1.5 text-sm">
      {rows.map((r, i) => (
        <li key={`${r.at}-${i}`} className="flex gap-3">
          <span className="w-24 shrink-0 text-xs text-muted-foreground tabular-nums" title={formatDateTime(r.at)}>
            {relativeTime(r.at, nowMs)}
          </span>
          <span className="min-w-0">
            <span className="font-medium">{r.label}</span>
            {r.description ? <span className="text-muted-foreground"> · {r.description}</span> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}

// ---------------- 7. Độ phủ ----------------
function Coverage({ ctx, error }: { ctx: IncidentContext | null; error: ApiError | null }) {
  if (!ctx) return <Muted>{error ? `Không đọc được bối cảnh: ${error.message}` : "Đang đọc…"}</Muted>;
  return (
    <div className="space-y-2 text-sm">
      <p className="text-muted-foreground">
        Cửa sổ <span className="tabular-nums">{formatDateTime(ctx.window_start)}</span> –{" "}
        <span className="tabular-nums">{formatDateTime(ctx.window_end)}</span> · nền = 30 phút trước alert đầu tiên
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
      <Section title={`Ảnh hưởng người dùng${ctx?.impact_services.length ? ` · ${ctx.impact_services.join(", ")}` : ""}`} icon={ActivityIcon}>
        <Impact ctx={ctx} error={ctxError} loading={ctxLoading} />
      </Section>

      <div className="grid gap-6 @4xl:grid-cols-2">
        <Section title="Bằng chứng mạnh nhất" icon={FileSearchIcon} action={<MoreLink onClick={() => onTab("evidence")}>Tất cả</MoreLink>}>
          <TopEvidence incident={incident} />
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

      <IncidentInfoCard incident={incident} className="shadow-none @4xl:max-w-[calc(50%-0.75rem)]" />
    </div>
  );
}
