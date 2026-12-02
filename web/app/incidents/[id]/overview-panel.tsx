"use client";

// Tab "Tổng quan" (G5-22, mặc định): SRE mở trang là thấy ngay, không cần LLM. Thứ tự:
//   1. Làm gì bây giờ — một câu (chờ duyệt + đếm ngược hết hạn / chờ gửi duyệt / không có thao tác an toàn / điều tra);
//      card Đề xuất đầy đủ (nút Gửi duyệt / Duyệt / Từ chối) ở cuối tab, nút "Mở đề xuất" cuộn tới
//   2. Ảnh hưởng — golden signals của service đầu vào so với nền trước alert (GET /incidents/{id}/context)
//   3. Nguyên nhân — kết luận agent, đường lan truyền, vì sao không phải nghi phạm hạng 1 (từ `ruled_out`)
//   4. Bằng chứng mạnh nhất (3) · 5. Vừa thay đổi gì · 6. Diễn biến (5 mốc cuối) · 7. Độ phủ dữ liệu
// Không có gì về chaos: backend đã lọc event Chaos Mesh. Thiếu dữ liệu thì nói thiếu, không đoán.
import {
  ActivityIcon,
  ArrowDownIcon,
  ArrowRightIcon,
  CheckCircle2Icon,
  CircleHelpIcon,
  ClockIcon,
  CrosshairIcon,
  DatabaseIcon,
  FileSearchIcon,
  HistoryIcon,
  TriangleAlertIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import {
  confidenceWithGloss,
  countdown,
  EVIDENCE_SOURCE_LABEL,
  FAULT_TYPE_LABEL,
  formatDateTime,
  relativeTime,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api";
import type { IncidentContext, IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { PropagationPath } from "./evidence-cards";
import { useNow } from "./hooks";
import { IncidentInfoCard } from "./incident-info";
import {
  CHANGE_LABEL,
  evidenceAnchor,
  formatSignal,
  nextStep,
  type NextStepKind,
  SIGNAL_LABEL,
  SOURCE_LABEL,
  topEvidence,
  whyNotTop,
} from "./overview";
import { ProposalSection } from "./proposal-panel";
import { NoActionBox } from "./rca-panel";
import { Sparkline } from "./sparkline";
import { buildTimeline } from "./timeline";

export type DetailTab = "overview" | "suspects" | "analysis" | "alerts" | "evidence" | "sources" | "timeline" | "postmortem" | "activity";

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

// ---------------- 1. Làm gì bây giờ ----------------
const STEP_TONE: Record<NextStepKind, string> = {
  decide: "border-warning/50 bg-warning/5",
  submit: "border-primary/40 bg-primary/5",
  running: "border-progress/40 bg-progress/5",
  done: "border-success/40 bg-success/5",
  failed: "border-critical/40 bg-critical/5",
  no_action: "border-info/40 bg-info/5",
  investigate: "border-warning/50 bg-warning/5",
  waiting: "border-muted-foreground/30 bg-muted/40",
};

/** Một khối gọn: việc cần làm ngay + đếm ngược hết hạn duyệt; nút cuộn tới card Đề xuất đầy đủ (cuối tab). */
function NowCard({ incident }: { incident: IncidentDetail }) {
  const nowMs = useNow(1000); // đếm ngược; chỉ khối này vẽ lại mỗi giây
  const step = nextStep(incident);
  const left = step.kind === "decide" ? countdown(step.proposal?.expires_at, nowMs) : null;
  return (
    <section aria-labelledby="now-heading" className={cn("rounded-lg border p-4", STEP_TONE[step.kind])}>
      <p id="now-heading" className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        Làm gì bây giờ
      </p>
      <div className="mt-1 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-base font-semibold wrap-break-word">{step.title}</p>
          <p className="mt-1 text-sm text-muted-foreground">{step.detail}</p>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          {step.kind === "decide" ? (
            <span className={cn("text-sm tabular-nums", left ? "font-semibold text-warning" : "text-critical")}>
              {left ? `hết hạn sau ${left}` : "đã hết hạn"}
            </span>
          ) : null}
          <Button
            variant="outline"
            size="sm"
            className="bg-card"
            onClick={() => document.getElementById("proposals")?.scrollIntoView({ behavior: "smooth", block: "start" })}
          >
            {step.proposal ? "Mở đề xuất" : "Tạo đề xuất"}
            <ArrowDownIcon aria-hidden />
          </Button>
        </div>
      </div>
    </section>
  );
}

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

// ---------------- 3. Nguyên nhân ----------------
function Cause({ incident, onTab }: { incident: IncidentDetail; onTab: (t: DetailTab) => void }) {
  const rca = incident.rca;
  if (!rca) {
    const running = incident.status === "new" || incident.status === "diagnosing";
    return <Muted>{running ? "Agent đang chẩn đoán; kết quả tự hiện khi xong." : "Chưa có kết quả chẩn đoán."}</Muted>;
  }
  const uncertain = rca.confidence === "uncertain" || !rca.root_cause;
  const why = whyNotTop(rca);
  return (
    <div className="space-y-3">
      {uncertain ? (
        <div className="rounded-lg border border-dashed border-warning/60 bg-warning/5 p-3 text-sm">
          <p className="flex items-center gap-2 font-semibold text-warning">
            <CircleHelpIcon className="size-4" aria-hidden />
            Chưa xác định
          </p>
          <p className="mt-1">{rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "Agent không đủ căn cứ để kết luận."}</p>
        </div>
      ) : (
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-mono text-base font-semibold text-critical">{rca.root_cause}</span>
          {rca.fault_type ? <Badge variant="outline">{FAULT_TYPE_LABEL[rca.fault_type]}</Badge> : null}
          <span className="text-muted-foreground">Độ tin cậy: {confidenceWithGloss(rca.confidence)}</span>
        </p>
      )}
      {rca.summary ? <p className="text-sm leading-relaxed text-foreground">{rca.summary}</p> : null}
      <PropagationPath incident={incident} />
      {why ? (
        <p className="rounded-lg bg-muted/60 p-3 text-sm">
          <span className="font-medium">
            Vì sao không phải <span className="font-mono">{why.suspect.service}</span> (điểm thống kê cao nhất,{" "}
            {why.suspect.score.toFixed(2)})?
          </span>{" "}
          {why.reason ?? "Agent không ghi lý do loại."}
          {why.evidenceIds.length ? <span className="text-muted-foreground"> [{why.evidenceIds.join(", ")}]</span> : null}{" "}
          <MoreLink onClick={() => onTab("suspects")}>Top-5 & đã loại</MoreLink>
        </p>
      ) : null}
      {!uncertain && rca.no_action ? <NoActionBox rca={rca} /> : null}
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
  onProposalChange,
  onRefresh,
  onTab,
}: {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  ctxLoading: boolean;
  onProposalChange: (p: Proposal) => void;
  onRefresh: () => void;
  onTab: (t: DetailTab) => void;
}) {
  const nowMs = useNow(30_000);
  return (
    <div className="space-y-6 p-4">
      <NowCard incident={incident} />

      <Section title={`Ảnh hưởng người dùng${ctx?.impact_services.length ? ` · ${ctx.impact_services.join(", ")}` : ""}`} icon={ActivityIcon}>
        <Impact ctx={ctx} error={ctxError} loading={ctxLoading} />
      </Section>

      <Section title="Nguyên nhân" icon={CrosshairIcon} action={<MoreLink onClick={() => onTab("analysis")}>Phân tích AI</MoreLink>}>
        <Cause incident={incident} onTab={onTab} />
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

      {/* Card Đề xuất đầy đủ (Gửi duyệt / Duyệt / Từ chối, dry-run, rollback, tự tạo đề xuất) — "Mở đề xuất" cuộn tới đây. */}
      <div className="grid items-start gap-6 @5xl:grid-cols-[minmax(0,1fr)_22rem]">
        <ProposalSection incident={incident} onProposalChange={onProposalChange} onRefresh={onRefresh} className="shadow-none" />
        <IncidentInfoCard incident={incident} className="shadow-none" />
      </div>
    </div>
  );
}
