"use client";

// Đầu trang chi tiết incident (G5-33): "NicoSight đang xử lý" — card tiến trình 5 bước + bước Post-mortem / Review
// (G6-10, sau khi incident kết thúc) (trái) + card theo bước (phải):
//   đang chẩn đoán → kết luận + độ tin cậy + đề xuất bằng lời thường + [Gửi duyệt / Duyệt] [Xem bằng chứng]
//   → đang chạy / đã chạy (các bước thực thi, trước → sau) → Incident đã xử lý.
// Bấm một bước ở card trái → card phải hiện chi tiết bước đó (alert đã gom, kết luận, đề xuất, ai duyệt, kết quả chạy);
// "Về bước hiện tại" quay lại. Tiến trình đổi (WebSocket) thì tự quay về bước hiện tại để không bỏ lỡ việc cần làm.
// Ô hỏi nhanh (QuickAsk, trang đặt dính đáy màn hình): gửi câu hỏi vào khung Trợ lý AI bên phải (cùng phiên chat của incident).
// Chi tiết kỹ thuật (lệnh, dry-run, top-5, bằng chứng…) vẫn ở các tab bên dưới. Dữ liệu: progress.ts (thuần, có test).
// Nút Duyệt / Gửi duyệt là ProposalButtons của card Đề xuất (cùng hộp thoại, cùng API); chỉ hiện cho vai trò được làm,
// vai trò khác thấy ProposalRoleNote ("Đã gửi duyệt · chờ Team Lead"...). Backend vẫn chặn sai vai trò.
// Màu: màu chủ đạo (primary, đổi ở Cài đặt) cho tiến trình / nhấn mạnh; success / warning / critical chỉ cho trạng thái.
// G6-17: id bằng chứng trong kết luận bấm được; hiện dry_run.output, phạm vi ảnh hưởng đủ cơ sở ở bước Duyệt,
// execution_output + giờ xong của Executor, no_action đủ lý do / bước / nguồn, Không chắc kèm summary + Langfuse, lỗi
// Prometheus thay cho dòng trước → sau, chi tiết alert ở bước Phát hiện.
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  BellIcon,
  CheckIcon,
  CircleCheckIcon,
  CircleHelpIcon,
  ClipboardListIcon,
  ExternalLinkIcon,
  FileSearchIcon,
  ListOrderedIcon,
  LoaderCircleIcon,
  MinusIcon,
  SparklesIcon,
  TriangleAlertIcon,
  UserRoundIcon,
  WrenchIcon,
  XIcon,
} from "lucide-react";
import { useState, type ReactNode, type Ref } from "react";

import { AskBar, askMotion } from "@/components/ask-bar";
import { ReviewStatusBadge, SeverityBadge } from "@/components/incident-badges";
import { CommandBox } from "@/components/command-box";
import { DateTime } from "@/components/date-time";
import {
  ALERT_SOURCE_LABEL,
  actionSentence,
  countdown,
  dateTimeTitle,
  describeAction,
  formatDateTime,
  kubectlCommand,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { errorMessage } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { CheckOutcome, IncidentContext, IncidentDetail, Proposal } from "@/lib/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { BlastRadiusView } from "./blast-radius";
import type { DetailTab } from "./detail-view";
import { EvidenceRefs, EvidenceText } from "./evidence-ref";
import { firstRun, uncertainLean } from "./evidence-refs";
import { useNow } from "./hooks";
import { dryRunWhen, podGoneHint, recheckReason, replicaChange, staleDiagnosis } from "./proposal-facts";
import { reviewStatusOf } from "./postmortem";
import {
  durationLabel,
  FAULT_PLAIN,
  humanOverride,
  incidentProgress,
  OUTCOME_LABEL,
  prometheusGap,
  recoveries,
  STATE_LABEL,
  type IncidentProgress,
  type ProgressOutcome,
  type ProgressStep,
  type ProgressStepKey,
  type ProgressStepState,
} from "./progress";
import { ActionError, ProposalButtons, ProposalRoleNote, useProposalAction } from "./proposal-panel";
import { canCreateProposal } from "./role-actions";
import { tidyNumbers } from "./readable";
import { ImpactLinks } from "./source-links";
import { formatDuration } from "./trace";
import { NoActionBox } from "./rca-panel";

const CARD = "rounded-2xl border bg-card p-5 shadow-sm";

const pad = (n: number) => n.toString().padStart(2, "0");
/** "09:42" giờ địa phương (ngày đầy đủ ở tooltip). */
function clock(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

type OnTab = (t: DetailTab) => void;

// ---------------- card trái: tiến trình ----------------

const OUTCOME_CLASS: Record<ProgressOutcome, string> = {
  active: "border-primary/30 bg-primary/10 text-primary",
  needs_human: "border-warning/40 bg-warning/10 text-warning",
  failed: "border-critical/40 bg-critical/10 text-critical",
  resolved: "border-success bg-success text-success-foreground",
};

function OutcomeBadge({ outcome, label }: { outcome: ProgressOutcome; label: string }) {
  return (
    <span className={cn("inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-xs font-semibold", OUTCOME_CLASS[outcome])}>
      {outcome === "resolved" ? (
        <CheckIcon className="size-3.5" aria-hidden />
      ) : (
        <span className={cn("size-1.5 rounded-full bg-current", outcome === "active" && "animate-pulse")} aria-hidden />
      )}
      {label}
    </span>
  );
}

/** Badge thứ hai (G6-15): SRE đã tự đề xuất thay AI. Cùng màu với nhãn bước "SRE làm thay AI". */
function OverrideBadge() {
  return (
    <span className="inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full border border-warning/30 bg-warning/10 px-2.5 text-xs font-semibold whitespace-nowrap text-warning">
      <UserRoundIcon className="size-3.5" aria-hidden />
      {STATE_LABEL.override}
    </span>
  );
}

function AgentHeader({ outcome, override, sub }: { outcome: ProgressOutcome; override: boolean; sub: string }) {
  return (
    <div className="flex flex-wrap items-start gap-3">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
        <SparklesIcon className="size-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 basis-24">
        <p className="text-lg leading-tight font-semibold">NicoSight</p>
        <p className="text-sm text-muted-foreground">{sub}</p>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        <OutcomeBadge outcome={outcome} label={OUTCOME_LABEL[outcome]} />
        {override ? <OverrideBadge /> : null}
      </div>
    </div>
  );
}

function StepDot({ state }: { state: ProgressStepState }) {
  const base = "relative z-10 flex size-6 shrink-0 items-center justify-center rounded-full";
  switch (state) {
    case "done":
      return (
        <span className={cn(base, "bg-primary text-primary-foreground")}>
          <CheckIcon className="size-3.5" strokeWidth={3} aria-hidden />
        </span>
      );
    case "current":
      return (
        <span className={cn(base, "border-[2.5px] border-primary bg-card")}>
          <span className="size-2 animate-pulse rounded-full bg-primary motion-reduce:animate-none" aria-hidden />
        </span>
      );
    case "attention":
      return (
        <span className={cn(base, "border-[2.5px] border-warning bg-warning/10 text-warning")}>
          <span className="text-xs leading-none font-bold" aria-hidden>
            !
          </span>
        </span>
      );
    case "failed":
      return (
        <span className={cn(base, "bg-critical text-critical-foreground")}>
          <XIcon className="size-3.5" strokeWidth={3} aria-hidden />
        </span>
      );
    case "skipped":
      return (
        <span className={cn(base, "border-2 border-dashed border-muted-foreground/40 bg-card text-muted-foreground")}>
          <MinusIcon className="size-3" aria-hidden />
        </span>
      );
    case "override":
      // G6-15: hổ phách đặc + hình người: bước xong nhưng do SRE làm thay AI (khác "attention" viền hổ phách + "!").
      return (
        <span className={cn(base, "bg-warning text-warning-foreground")} title={STATE_LABEL.override}>
          <UserRoundIcon className="size-3.5" strokeWidth={2.5} aria-hidden />
        </span>
      );
    case "todo":
      return <span className={cn(base, "border-2 border-border bg-card")} />;
    default: {
      const never: never = state;
      return never;
    }
  }
}

const LABEL_CLASS: Record<ProgressStepState, string> = {
  done: "text-foreground",
  current: "text-primary",
  attention: "text-warning",
  failed: "text-critical",
  todo: "text-muted-foreground",
  skipped: "text-muted-foreground",
  override: "text-warning",
};

/** Màu đoạn nối xuống bước sau: bước xong → primary, người làm thay AI → hổ phách. */
const LINE_CLASS: Record<ProgressStepState, string> = {
  done: "bg-primary",
  override: "bg-warning/70",
  current: "bg-border",
  attention: "bg-border",
  failed: "bg-border",
  todo: "bg-border",
  skipped: "bg-border",
};

function StepRow({
  s,
  last,
  selected,
  onSelect,
  extra,
}: {
  s: ProgressStep;
  last: boolean;
  selected: boolean;
  onSelect: (() => void) | null;
  extra?: ReactNode;
}) {
  const t = clock(s.at);
  const body = (
    <>
      <div className="flex min-h-6 flex-wrap items-center gap-x-3 gap-y-1">
        <span className={cn("text-[15px] font-semibold", LABEL_CLASS[s.state])}>{s.label}</span>
        <span className="sr-only">: {STATE_LABEL[s.state]}</span>
        {s.state === "override" ? (
          <span className="rounded-full bg-warning/15 px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap text-warning" aria-hidden>
            {STATE_LABEL.override}
          </span>
        ) : null}
        {t ? (
          <span className="ml-auto shrink-0 text-xs text-muted-foreground tabular-nums" title={dateTimeTitle(s.at)}>
            {t}
          </span>
        ) : null}
      </div>
      {s.ai ? <p className="mt-0.5 text-sm wrap-break-word text-muted-foreground">{s.ai}</p> : null}
      {s.note ? (
        <p
          className={cn(
            "mt-0.5 text-sm wrap-break-word",
            s.state === "todo" || s.state === "skipped" ? "text-muted-foreground/80" : s.state === "override" ? "font-medium text-warning" : "text-muted-foreground",
          )}
        >
          {s.note}
        </p>
      ) : null}
    </>
  );
  return (
    <li className="relative flex gap-3.5 pb-3 last:pb-0" aria-current={s.state === "current" ? "step" : undefined}>
      <div className="relative flex w-6 flex-none justify-center pt-1.5">
        {!last ? (
          <span
            className={cn("absolute top-7.5 -bottom-4.5 w-[3px] rounded-full", LINE_CLASS[s.state])}
            aria-hidden
          />
        ) : null}
        <StepDot state={s.state} />
      </div>
      <div className="min-w-0 flex-1">
        {onSelect ? (
          <button
            type="button"
            onClick={onSelect}
            aria-pressed={selected}
            title={selected ? "Đang xem bước này" : "Xem chi tiết bước này"}
            className={cn(
              "-mx-2 block w-[calc(100%+1rem)] cursor-pointer rounded-lg px-2 py-1.5 text-left transition-colors outline-none hover:bg-muted/70 focus-visible:ring-2 focus-visible:ring-ring",
              selected && "bg-primary/8 ring-1 ring-primary/30 hover:bg-primary/10",
            )}
          >
            {body}
          </button>
        ) : (
          <div className="py-1.5">{body}</div>
        )}
        {extra}
      </div>
    </li>
  );
}

/** Đếm ngược hết hạn duyệt — chỉ khối nhỏ này vẽ lại mỗi giây. */
function ExpiryCountdown({ p }: { p: Proposal }) {
  const now = useNow(1000);
  const left = countdown(p.expires_at, now);
  return (
    <p className={cn("text-sm font-medium tabular-nums", left ? "text-warning" : "text-critical")}>
      {left ? `Hết hạn sau ${left}` : "Đã quá hạn duyệt"}
    </p>
  );
}

function ProgressCard({
  incident,
  progress,
  selected,
  onSelect,
}: {
  incident: IncidentDetail;
  progress: IncidentProgress;
  selected: ProgressStepKey;
  onSelect: (k: ProgressStepKey) => void;
}) {
  const p = progress.proposal;
  const sub =
    progress.outcome === "resolved" && incident.resolved_at
      ? `Đã xử lý lúc ${clock(incident.resolved_at)}${p?.approver ? ` · ${p.approver} duyệt` : ""}`
      : "SRE Agent · trên incident này";
  return (
    <section aria-labelledby="progress-heading" data-tour="incident-progress" className={CARD}>
      <h2 id="progress-heading" className="sr-only">
        Tiến trình xử lý incident
      </h2>
      <AgentHeader outcome={progress.outcome} override={progress.override} sub={sub} />
      <ol className="mt-4">
        {progress.steps.map((s, i) => (
          <StepRow
            key={s.key}
            s={s}
            last={i === progress.steps.length - 1}
            selected={selected === s.key}
            onSelect={s.state === "todo" ? null : () => onSelect(s.key)}
            extra={s.key === "approve" && s.state === "current" && p?.status === "pending" ? <ExpiryCountdown p={p} /> : null}
          />
        ))}
      </ol>
      <p className="mt-3 text-xs text-muted-foreground">Bấm một bước để xem chi tiết.</p>
    </section>
  );
}

// ---------------- khối dùng chung của card phải ----------------

function Label({ children }: { children: ReactNode }) {
  return <p className="text-xs font-medium text-muted-foreground">{children}</p>;
}

const CONF_LEVEL = { high: 3, medium: 2, uncertain: 1 } as const;
const CONF_TEXT = { high: "Độ tin cậy cao", medium: "Độ tin cậy trung bình", uncertain: "Chưa chắc" } as const;

/** Thanh 3 nấc (backend chỉ có mức, không có %): cao 3/3, trung bình 2/3, không chắc 1/3. */
function ConfidenceMeter({ confidence }: { confidence: keyof typeof CONF_LEVEL }) {
  const level = CONF_LEVEL[confidence];
  const tone = confidence === "uncertain" ? "bg-warning" : "bg-primary";
  return (
    <div className="mt-3 flex items-center gap-3">
      <div className="flex flex-1 gap-1" role="img" aria-label={`${CONF_TEXT[confidence]} (${level}/3)`}>
        {[1, 2, 3].map((i) => (
          <span key={i} className={cn("h-1.5 flex-1 rounded-full", i <= level ? tone : "bg-border")} />
        ))}
      </div>
      <span
        className={cn(
          "shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold",
          confidence === "uncertain" ? "bg-warning/10 text-warning" : "bg-primary/10 text-primary",
        )}
      >
        {CONF_TEXT[confidence]}
      </span>
    </div>
  );
}

/** Link các bước agent trên Langfuse (chỉ https, ẩn khi tracing tắt). */
function LangfuseLink({ url }: { url: string | null }) {
  if (!url?.startsWith("https://")) return null;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 text-sm text-link">
      Mở trên Langfuse
      <ExternalLinkIcon className="size-3.5" aria-hidden />
    </a>
  );
}

/** Bằng chứng agent trích cho kết luận (runs[0].evidence_ids), chip bấm được mở tab Bằng chứng. */
function CitedEvidence({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca!;
  const run = firstRun(rca);
  const ids = run?.evidenceIds.length ? run.evidenceIds : rca.evidence.map((e) => e.id);
  if (!ids.length) return null;
  return (
    <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
      Bằng chứng
      <EvidenceRefs ids={ids} />
    </p>
  );
}

function RootCause({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca!;
  if (rca.confidence === "uncertain" || !rca.root_cause) {
    const lean = uncertainLean(rca);
    return (
      <div className="rounded-xl border border-warning/40 bg-warning/5 p-4">
        <p className="flex items-center gap-2 text-sm font-semibold text-warning">
          <CircleHelpIcon className="size-4" aria-hidden />
          Chưa xác định được nguyên nhân
        </p>
        <p className="mt-1 text-sm">{rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "NicoSight không đủ căn cứ để kết luận."}</p>
        {lean ? <p className="mt-1 text-sm font-medium">{lean.sentence}</p> : null}
        {/* Summary giữ lỗi thật ("Agent lỗi: …") và lập luận của agent; trước đây bị ẩn ở nhánh này. */}
        {rca.summary ? (
          <p className="mt-1 text-sm text-muted-foreground">
            <EvidenceText text={rca.summary} unverified="separate" />
          </p>
        ) : null}
        <p className="mt-1 text-sm text-muted-foreground">SRE điều tra tiếp; có thể tự tạo đề xuất trong danh sách thao tác cho phép.</p>
        <LangfuseLink url={rca.trace_url} />
      </div>
    );
  }
  const path = rca.propagation_path.length > 1 ? rca.propagation_path : null;
  return (
    <div className="rounded-xl border bg-card p-4">
      <Label>Nguyên nhân gốc</Label>
      <p className="mt-1 text-lg leading-snug">
        <span className="font-semibold text-primary">{rca.root_cause}</span>
        {rca.fault_type ? <span className="text-foreground/80"> · {FAULT_PLAIN[rca.fault_type]}</span> : null}
      </p>
      {rca.summary ? (
        <p className="mt-1 text-sm text-muted-foreground">
          <EvidenceText text={rca.summary} unverified="separate" />
        </p>
      ) : null}
      <CitedEvidence incident={incident} />
      {path ? (
        <p className="mt-2 flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          Lan qua
          {path.map((svc, i) => (
            <span key={`${svc}-${i}`} className="inline-flex items-center gap-1">
              {i > 0 ? <ArrowRightIcon className="size-3" aria-label="tới" /> : null}
              <span className="font-mono">{svc}</span>
            </span>
          ))}
        </p>
      ) : null}
      <ConfidenceMeter confidence={rca.confidence} />
    </div>
  );
}

function ProposedFix({ incident, p }: { incident: IncidentDetail; p: Proposal | null }) {
  const na = incident.rca?.no_action;
  const ai = humanOverride(incident, p);
  if (!p) {
    // Cùng hộp với tab Phân tích AI: lý do, giải thích, bước gợi ý, chuyển cho ai, nguồn (AI / hệ thống), link audit.
    return na ? <NoActionBox rca={incident.rca!} incidentId={incident.id} /> : null;
  }
  return (
    <div className={cn("rounded-xl border bg-card p-4", ai && "border-warning/40")}>
      {ai ? (
        // G6-15: tách rõ AI kết luận gì và người làm gì thay.
        <div className="mb-3 rounded-lg bg-muted/60 p-2.5 text-sm">
          <p className="font-medium">{ai}</p>
          {na?.explanation ? <p className="mt-0.5 text-muted-foreground">{na.explanation}</p> : null}
        </div>
      ) : null}
      <Label>{ai ? `Đề xuất khắc phục · ${p.created_by} tự đề xuất, không theo AI` : "Đề xuất khắc phục"}</Label>
      <p className={cn("mt-1 text-base font-semibold", ai ? "text-warning" : "text-primary")}>{actionSentence(p)}</p>
      {kubectlCommand(p) ? <CommandBox command={kubectlCommand(p)!} className="mt-2" /> : null}
      {p.rationale ? <p className="mt-2 text-sm">{p.rationale}</p> : null}
      {p.status === "rejected" ? (
        <p className="mt-2 rounded-lg bg-critical/5 p-2.5 text-sm text-critical">
          {p.approver ?? "Team Lead"} từ chối{p.reject_reason ? `: ${p.reject_reason}` : ""}
        </p>
      ) : p.status === "expired" && incident.status !== "resolved" ? (
        <p className="mt-2 rounded-lg bg-warning/5 p-2.5 text-sm text-warning">Quá 15 phút chưa có quyết định. SRE cần gửi duyệt lại.</p>
      ) : null}
    </div>
  );
}

function DecisionRow({ incident, p, onProposalChange, onTab }: { incident: IncidentDetail; p: Proposal | null; onProposalChange: (p: Proposal) => void; onTab: OnTab }) {
  const action = useProposalAction(onProposalChange);
  return (
    <div className="space-y-3">
      {p ? <ProposalRoleNote p={p} incident={incident} /> : null}
      <div className="grid gap-2 sm:auto-cols-fr sm:grid-flow-col [&>button]:w-full">
        {p ? <ProposalButtons p={p} incident={incident} action={action} /> : null}
        <Button variant="outline" size="lg" className="px-3" onClick={() => onTab("evidence")}>
          <FileSearchIcon aria-hidden />
          Xem bằng chứng
        </Button>
      </div>
      {action.error && action.failed === "submit" ? <ActionError error={action.error} onDismiss={action.clearError} /> : null}
    </div>
  );
}

type RunStepState = "done" | "fail" | "running" | "waiting" | "skipped";

/** Nút tròn của một bước thực thi (nhỏ hơn StepDot bên trái một bậc); đang chạy: chỉ viền màu chủ đạo + icon quay. */
function RunIcon({ state }: { state: RunStepState }) {
  const base = "relative z-10 flex size-5 shrink-0 items-center justify-center rounded-full";
  if (state === "done")
    return (
      <span className={cn(base, "bg-primary text-primary-foreground")} aria-label="đạt">
        <CheckIcon className="size-3" strokeWidth={3} aria-hidden />
      </span>
    );
  if (state === "fail")
    return (
      <span className={cn(base, "bg-critical text-critical-foreground")} aria-label="không đạt">
        <XIcon className="size-3" strokeWidth={3} aria-hidden />
      </span>
    );
  if (state === "running")
    return (
      <span className={cn(base, "border-2 border-primary bg-card text-primary")} aria-label="đang chạy">
        <LoaderCircleIcon className="size-3 animate-spin motion-reduce:animate-none" strokeWidth={3} aria-hidden />
      </span>
    );
  if (state === "skipped")
    return (
      <span className={cn(base, "bg-muted text-muted-foreground")} aria-label="bỏ qua">
        <MinusIcon className="size-3" strokeWidth={3} aria-hidden />
      </span>
    );
  return <span className={cn(base, "border-2 border-border bg-card")} aria-label="chờ" />;
}

/** Các bước sau khi duyệt, cùng nguồn với card Đề xuất (recheck, status, execution_output). */
function runSteps(p: Proposal): { label: string; state: RunStepState }[] {
  // G6-17: not_run = không chạy vì bước trước đã chặn (trước đây ghi "fail" → ✗ sai bước)
  const check = (v: CheckOutcome | undefined): RunStepState =>
    v === "pass" ? "done" : v === "fail" ? "fail" : v === "not_run" ? "skipped" : p.status === "executing" ? "running" : "waiting";
  const recheckFailed = p.recheck ? p.recheck.policy === "fail" || p.recheck.dry_run === "fail" : false;
  const exec: RunStepState =
    p.status === "executing" ? (p.recheck ? "running" : "waiting") : p.status === "executed" ? "done" : recheckFailed ? "skipped" : "fail";
  return [
    { label: "Kiểm tra lại quyền và danh sách cho phép", state: check(p.recheck?.policy) },
    { label: "Chạy thử lại (dry-run) ngay trước khi làm", state: check(p.recheck?.dry_run) },
    { label: `${actionSentence(p)}${p.status === "rolled_back" ? " · đã hoàn tác" : ""}`, state: exec },
  ];
}

/** Executor chỉ chờ rollout xong / pod Ready (src/hitl/executor.py), không đo lại triệu chứng → nhãn nói đúng vậy. */
const doneLabel = (p: Proposal) => (p.action === "delete_pod" ? "Pod đã tạo lại (Ready)" : "Rollout hoàn tất (pod Ready)");

function RunBox({ p, onTab }: { p: Proposal; onTab?: OnTab }) {
  const reason = recheckReason(p);
  const hint = podGoneHint(p);
  const ok = p.status === "executed";
  const running = p.status === "executing";
  const took = durationLabel(p.decided_at, p.finished_at);
  return (
    <div className={cn("rounded-xl border-2 bg-card p-4", ok || running ? "border-primary/50" : "border-critical/50")}>
      <p className="font-semibold">Executor của NicoSight</p>
      <p className="font-mono text-xs text-muted-foreground">{describeAction(p)}</p>
      <span
        className={cn(
          "mt-2 inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
          running
            ? "border-primary/40 bg-primary/10 text-primary"
            : ok
              ? "border-success/40 bg-success/10 text-success"
              : "border-critical/40 bg-critical/10 text-critical",
        )}
      >
        <span className={cn("size-1.5 rounded-full bg-current", running && "animate-pulse")} aria-hidden />
        {running ? "Đang chạy" : ok ? doneLabel(p) : p.status === "rolled_back" ? "Thất bại · đã hoàn tác" : "Dừng · chuyển người xử lý"}
        {took ? ` · ${took}` : ""}
      </span>
      <ol className="mt-3">
        {/* Nối thành thanh tiến trình như cột bên trái: đoạn nối sau bước đã đạt tô màu chủ đạo. */}
        {runSteps(p).map((s, i, all) => (
          <li key={s.label} className="relative flex gap-3 pb-3 last:pb-0">
            <div className="relative flex w-5 flex-none justify-center pt-px">
              {i < all.length - 1 ? (
                <span
                  className={cn("absolute top-5 -bottom-3 w-[2.5px] rounded-full", s.state === "done" ? "bg-primary" : "bg-border")}
                  aria-hidden
                />
              ) : null}
              <RunIcon state={s.state} />
            </div>
            {/* Bước đang chạy / đã chạy (đạt hoặc lỗi) đậm; chưa chạy hoặc bị bỏ qua thì mờ, chữ thường. */}
            <span
              className={cn(
                "min-h-5 text-sm leading-5",
                s.state === "waiting" || s.state === "skipped" ? "font-normal text-muted-foreground opacity-70" : "font-medium text-foreground",
              )}
            >
              {s.label}
            </span>
          </li>
        ))}
      </ol>
      {p.finished_at ? (
        <p className="mt-3 text-xs text-muted-foreground tabular-nums">Xong lúc {formatDateTime(p.finished_at)}</p>
      ) : null}
      {p.execution_output ? (
        <pre className="mt-2 max-h-40 overflow-auto rounded-lg bg-muted/60 p-2.5 font-mono text-xs whitespace-pre-wrap [overflow-wrap:anywhere]">
          {p.execution_output}
        </pre>
      ) : null}
      {ok ? (
        <p className="mt-2 text-xs text-muted-foreground">Chỉ xác nhận pod đã Ready; triệu chứng đã hết hay chưa xem ở dòng trước → sau.</p>
      ) : null}
      {reason ? (
        <p className="mt-3 rounded-lg bg-critical/10 p-2.5 text-xs text-critical">
          <span className="font-semibold">Vì sao dừng: </span>
          {reason}
        </p>
      ) : null}
      {hint ? <PodGoneHint hint={hint} onTab={onTab} /> : null}
      {/* p.error = "Dry-run lại … thất bại: <lý do>": đã có ở "Vì sao dừng" thì không lặp. */}
      {p.error && !(reason && p.error.endsWith(reason)) ? (
        <p className="mt-3 rounded-lg bg-critical/10 p-2.5 font-mono text-xs break-all text-critical">{p.error}</p>
      ) : null}
    </div>
  );
}

function RecoveryRows({ ctx, ctxError }: { ctx: IncidentContext | null; ctxError: ApiError | null }) {
  const rows = recoveries(ctx);
  const gap = prometheusGap(ctx, ctxError ? errorMessage(ctxError) : null);
  if (gap) {
    return (
      <p className="flex items-start gap-2 rounded-xl border border-warning/40 bg-warning/5 px-4 py-2.5 text-sm text-warning">
        <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span className="min-w-0 wrap-break-word">{gap}. Chưa kiểm được triệu chứng đã về mức nền.</span>
      </p>
    );
  }
  if (!rows.length || !ctx) return null;
  // G6-17: căn cứ của "về mức nền" (nền, ngưỡng, lúc đỉnh, lúc đo) + link Prometheus / Grafana đúng PromQL và cửa sổ.
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.label} className="rounded-xl border bg-card px-4 py-2.5 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              {r.label}
              <span title={RECOVERY_ENTRY_HINT} className="inline-flex cursor-help" aria-label={RECOVERY_ENTRY_HINT}>
                <CircleHelpIcon className="size-3.5" aria-hidden />
              </span>
              <ImpactLinks series={r.series} range={{ start: ctx.window_start, end: ctx.window_end }} />
            </span>
            <span className="font-semibold tabular-nums">
              {r.peak} → <span className={r.backToBaseline ? "text-success" : undefined}>{r.now}</span>
              {r.backToBaseline ? <span className="ml-2 text-xs font-medium text-success">về mức nền</span> : null}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
            nền {r.baseline} (median 30&apos; trước alert)
            {r.peakAt ? (
              <>
                {" "}
                · đỉnh lúc <DateTime iso={r.peakAt} />
              </>
            ) : null}
            {r.nowAt ? (
              <>
                {" "}
                · đo lúc <DateTime iso={r.nowAt} />
              </>
            ) : null}{" "}
            · ngưỡng ≤ 1,5 × nền
          </p>
        </li>
      ))}
    </ul>
  );
}

const RECOVERY_ENTRY_HINT =
  "Service đầu vào (người dùng gọi trực tiếp): dòng này đo ảnh hưởng người dùng thấy, không phải service gây lỗi. " +
  "Giá trị sau là điểm cuối cửa sổ đọc Prometheus (incident đã đóng: 5 phút sau khi resolved), không phải bây giờ.";

function Banner({ tone, icon: Icon, children }: { tone: "success" | "critical" | "info"; icon: typeof CheckIcon; children: ReactNode }) {
  const cls = {
    success: "border-success/40 bg-success/10 text-success",
    critical: "border-critical/40 bg-critical/10 text-critical",
    info: "border-border bg-muted/50 text-muted-foreground",
  }[tone];
  return (
    <p className={cn("flex items-center justify-center gap-2 rounded-xl border px-4 py-3 text-sm font-semibold", cls)}>
      <Icon className="size-4.5" aria-hidden />
      {children}
    </p>
  );
}

/** Chữ nút sang tab Post-mortem theo review (G6-10); backend không gửi review_status thì giữ câu cũ. */
const POSTMORTEM_HINT: Record<string, string> = {
  pending: "Việc còn lại: viết và lưu post-mortem",
  changes_requested: "Việc còn lại: sửa post-mortem theo góp ý của Team Lead",
  in_review: "Post-mortem đang chờ Team Lead review",
  closed: "Xem post-mortem (đã duyệt)",
  not_required: "Không cần post-mortem · vẫn có thể viết",
};

function PostMortemHint({ incident, onTab }: { incident: IncidentDetail; onTab: OnTab }) {
  const status = reviewStatusOf(incident);
  return (
    <Button variant="outline" className="w-full" onClick={() => onTab("postmortem")}>
      <ClipboardListIcon aria-hidden />
      {(status && POSTMORTEM_HINT[status]) ?? "Việc còn lại: xem và lưu post-mortem"}
    </Button>
  );
}

function Diagnosing({ incident }: { incident: IncidentDetail }) {
  const running = incident.status === "new" || incident.status === "diagnosing";
  return (
    <>
      <p className="flex items-center gap-2 font-semibold">
        {running ? <LoaderCircleIcon className="size-4.5 animate-spin text-primary" aria-hidden /> : <TriangleAlertIcon className="size-4.5 text-warning" aria-hidden />}
        {running ? "NicoSight đang chẩn đoán" : "Chưa có kết quả chẩn đoán"}
      </p>
      <p className="text-sm text-muted-foreground">
        {running
          ? "Đang đọc metrics, trace, log và topology của các service có alert. Kết quả tự hiện ở đây khi xong."
          : "Chẩn đoán không cho kết quả. SRE xem Ảnh hưởng và Vừa thay đổi gì ở tab Tổng quan bên dưới."}
      </p>
      {running ? (
        <div className="space-y-2.5 rounded-xl border bg-card p-4" aria-hidden>
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-5 w-3/4" />
          <Skeleton className="h-1.5 w-full" />
        </div>
      ) : null}
    </>
  );
}

function Execution({
  incident,
  ctx,
  ctxError,
  p,
  onTab,
}: {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  p: Proposal;
  onTab: OnTab;
}) {
  const resolved = incident.status === "resolved";
  return (
    <>
      <p className="text-base">
        {p.status === "executing" ? "Đang chạy " : p.status === "executed" ? "Đã chạy " : "Không chạy được "}
        <span className="font-semibold text-primary">{actionSentence(p)}</span>
        {p.approver ? <span className="text-muted-foreground"> · {p.approver} duyệt</span> : null}
      </p>
      <RunBox p={p} onTab={onTab} />
      <RecoveryRows ctx={ctx} ctxError={ctxError} />
      {resolved ? (
        <Banner tone="success" icon={CircleCheckIcon}>
          Incident đã xử lý
        </Banner>
      ) : p.status === "executed" ? (
        <Banner tone="info" icon={LoaderCircleIcon}>
          Đã chạy xong · chờ alert hết để đóng incident
        </Banner>
      ) : p.status === "executing" ? null : (
        <Banner tone="critical" icon={TriangleAlertIcon}>
          Cần SRE xử lý tay hoặc tạo đề xuất khác
        </Banner>
      )}
      {resolved ? <PostMortemHint incident={incident} onTab={onTab} /> : null}
    </>
  );
}

const ran = (p: Proposal | null): p is Proposal =>
  !!p && (p.status === "executing" || p.status === "executed" || p.status === "rolled_back" || p.status === "escalated");

// ---------------- card phải: mặc định theo bước hiện tại ----------------

interface StageProps {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  progress: IncidentProgress;
  onProposalChange: (p: Proposal) => void;
  onTab: OnTab;
}

function CurrentStage({ incident, ctx, ctxError, progress, onProposalChange, onTab }: StageProps) {
  const rca = incident.rca;
  const p = progress.proposal;
  const resolved = incident.status === "resolved";
  if (!rca && !resolved) return <Diagnosing incident={incident} />;
  if (ran(p)) return <Execution incident={incident} ctx={ctx} ctxError={ctxError} p={p} onTab={onTab} />;
  if (resolved) {
    return (
      <>
        {rca ? <RootCause incident={incident} /> : null}
        <RecoveryRows ctx={ctx} ctxError={ctxError} />
        <Banner tone="success" icon={CircleCheckIcon}>
          Incident đã xử lý · alert tự hết, không cần thao tác
        </Banner>
        <PostMortemHint incident={incident} onTab={onTab} />
      </>
    );
  }
  return (
    <>
      <RootCause incident={incident} />
      <ProposedFix incident={incident} p={p} />
      {!p && !rca?.no_action ? <CreateProposalLink onTab={onTab} /> : null}
      <DecisionRow incident={incident} p={p} onProposalChange={onProposalChange} onTab={onTab} />
    </>
  );
}

/** G6-17: đề xuất xoá pod dừng vì pod đã không còn: nói chuyện gì xảy ra và bước tiếp theo. */
function PodGoneHint({ hint, onTab }: { hint: { title: string; next: string }; onTab?: OnTab }) {
  return (
    <div className="mt-3 space-y-2 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
      <p className="font-medium">{hint.title}</p>
      <p className="text-muted-foreground">{hint.next}</p>
      {onTab ? <CreateProposalLink onTab={onTab} label="Tạo đề xuất mới" /> : null}
    </div>
  );
}

/** Chỉ SRE tạo được đề xuất (backend ROLE_FORBIDDEN với vai trò khác) → Team Lead không thấy nút. */
function CreateProposalLink({ onTab, label = "Tự tạo đề xuất" }: { onTab: OnTab; label?: string }) {
  const { user } = useAuth();
  if (!canCreateProposal(user)) return null;
  return (
    <Button variant="outline" onClick={() => onTab("proposals")}>
      <WrenchIcon aria-hidden />
      {label}
    </Button>
  );
}

// ---------------- card phải: chi tiết một bước (khi bấm ở card trái) ----------------

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 border-b py-2 text-sm last:border-b-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-right font-medium wrap-break-word">{children}</dd>
    </div>
  );
}

function TabLink({ onClick, icon: Icon, children }: { onClick: () => void; icon: typeof CheckIcon; children: ReactNode }) {
  return (
    <Button variant="outline" size="sm" onClick={onClick}>
      <Icon aria-hidden />
      {children}
    </Button>
  );
}

function DetectDetail({ incident, onTab }: { incident: IncidentDetail; onTab: OnTab }) {
  const alerts = [...incident.alerts].sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  const n = incident.alert_ids.length;
  return (
    <>
      <p className="text-sm text-muted-foreground">
        {n > 1
          ? `NicoSight gom ${n} alert có cùng nguyên nhân (gần nhau về thời gian, các service gọi nhau) thành 1 incident, nên chỉ cần xử lý một lần.`
          : "Incident mở từ 1 alert."}
      </p>
      <ul className="divide-y rounded-xl border bg-card">
        {alerts.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm">
            <span className="w-12 shrink-0 text-xs text-muted-foreground tabular-nums" title={dateTimeTitle(a.starts_at)}>
              {clock(a.starts_at)}
            </span>
            <span className="font-medium">{a.name}</span>
            {a.service ? <span className="font-mono text-xs text-muted-foreground">{a.service}</span> : null}
            <span className="ml-auto flex items-center gap-2">
              <span className="text-xs text-muted-foreground">{ALERT_SOURCE_LABEL[a.source] ?? a.source}</span>
              <SeverityBadge severity={a.severity} />
              {a.status === "resolved" ? (
                <span className="text-xs text-success" title={dateTimeTitle(a.ends_at)}>
                  đã hết{a.ends_at ? ` lúc ${clock(a.ends_at)}` : ""}
                </span>
              ) : null}
            </span>
            {a.summary ? <p className="basis-full pl-15 text-xs wrap-break-word text-muted-foreground">{tidyNumbers(a.summary)}</p> : null}
          </li>
        ))}
        {!alerts.length ? <li className="px-4 py-2.5 text-sm text-muted-foreground">Chưa tải được danh sách alert.</li> : null}
      </ul>
      <div className="flex flex-wrap gap-2">
        <TabLink onClick={() => onTab("alerts")} icon={BellIcon}>
          Bảng alert đầy đủ
        </TabLink>
      </div>
    </>
  );
}

function DiagnoseDetail({ incident, onTab }: { incident: IncidentDetail; onTab: OnTab }) {
  const rca = incident.rca;
  if (!rca) return <Diagnosing incident={incident} />;
  // "754 s" khó đọc → "12 phút 34 s" (G6-17).
  const took = rca.elapsed_s ? formatDuration(rca.elapsed_s * 1000) : durationLabel(rca.started_at, rca.finished_at);
  return (
    <>
      <RootCause incident={incident} />
      <dl className="rounded-xl border bg-card px-4">
        <Fact label="Nghi phạm đã xét">{rca.top5.length} service</Fact>
        <Fact label="Đã loại có lý do">{rca.ruled_out.length} service</Fact>
        <Fact label="Bằng chứng">{rca.evidence.length}</Fact>
        {took ? <Fact label="Thời gian chẩn đoán">{took}</Fact> : null}
      </dl>
      <div className="flex flex-wrap gap-2">
        <TabLink onClick={() => onTab("analysis")} icon={SparklesIcon}>
          Phân tích AI
        </TabLink>
        <TabLink onClick={() => onTab("suspects")} icon={ListOrderedIcon}>
          Top-5 & đã loại
        </TabLink>
        <TabLink onClick={() => onTab("evidence")} icon={FileSearchIcon}>
          Bằng chứng
        </TabLink>
      </div>
    </>
  );
}

function DryRunOutput({ ok, output }: { ok: boolean; output: string }) {
  const box = (
    <pre
      className={cn(
        "mt-1 max-h-40 overflow-auto rounded-lg p-2.5 text-left font-mono text-xs whitespace-pre-wrap [overflow-wrap:anywhere]",
        ok ? "bg-muted/60" : "bg-critical/10 text-critical",
      )}
    >
      {output}
    </pre>
  );
  return (
    <div className="border-b py-2 text-sm last:border-b-0">
      {ok ? (
        <details>
          <summary className="cursor-pointer text-muted-foreground">Kết quả dry-run</summary>
          {box}
        </details>
      ) : (
        <>
          <p className="text-muted-foreground">Kết quả dry-run</p>
          {box}
        </>
      )}
    </div>
  );
}

// ---------------- G6-17: số liệu của đề xuất kèm thời điểm / nguồn (proposal-facts.ts) ----------------
function DryRunWhenFact({ p }: { p: Proposal }) {
  const now = useNow(30_000);
  const when = dryRunWhen(p.dry_run, now);
  return when ? <span className="block text-xs text-muted-foreground">{when}</span> : null;
}

function ReplicaFact({ p }: { p: Proposal }) {
  const r = replicaChange(p);
  return (
    <span>
      <span className="tabular-nums">
        {r.from ?? "?"} → {r.to ?? "?"}
      </span>
      <span className="ml-1.5 text-xs text-muted-foreground">
        {r.measured === "executed" ? "(trước khi chạy)" : r.measured === "created" ? "(đọc lúc tạo đề xuất)" : "(không đọc được số hiện tại)"}
      </span>
    </span>
  );
}

function StaleDiagnosisFact({ incident, p }: { incident: IncidentDetail; p: Proposal }) {
  const stale = staleDiagnosis(p, incident.rca);
  if (!stale) return null;
  return (
    <Fact label="Chẩn đoán">
      <span className="text-warning">
        Đề xuất từ lần chẩn đoán lúc {formatDateTime(stale.proposalAt)}, khác kết luận đang hiện ({formatDateTime(stale.rcaAt)})
      </span>
    </Fact>
  );
}

function ProposeDetail({ incident, p, onProposalChange, onTab }: { incident: IncidentDetail; p: Proposal | null; onProposalChange: (p: Proposal) => void; onTab: OnTab }) {
  if (!p) {
    return (
      <>
        <ProposedFix incident={incident} p={null} />
        {!incident.rca?.no_action ? <p className="text-sm text-muted-foreground">Chưa có đề xuất.</p> : null}
        {incident.status !== "resolved" && !incident.rca?.no_action ? <CreateProposalLink onTab={onTab} /> : null}
      </>
    );
  }
  return (
    <>
      <ProposedFix incident={incident} p={p} />
      <dl className="rounded-xl border bg-card px-4">
        <Fact label="Tạo bởi">
          {p.created_by === "agent"
            ? "NicoSight (từ kết luận chẩn đoán)"
            : humanOverride(incident, p)
              ? `${p.created_by} (tự đề xuất thay AI)`
              : `${p.created_by} (theo gợi ý AI)`}
        </Fact>
        <Fact label="Tạo lúc">{formatDateTime(p.created_at)}</Fact>
        <Fact label="Chạy thử (dry-run)">
          {p.dry_run ? (
            <span className={p.dry_run.ok ? "text-success" : "text-critical"}>{p.dry_run.ok ? "Đạt" : "Lỗi"}</span>
          ) : (
            <span className="text-muted-foreground">Chưa chạy</span>
          )}
          <DryRunWhenFact p={p} />
        </Fact>
        {p.action === "scale" ? (
          <Fact label="Số replica">
            <ReplicaFact p={p} />
          </Fact>
        ) : null}
        {p.action === "rollout_undo" ? (
          <Fact label="Quay về">
            <span className="tabular-nums">
              revision {p.from_revision ?? "?"} → {p.revision ?? "?"}
            </span>
            {p.undo_diff ? <span className="block font-mono text-xs break-all text-muted-foreground">{p.undo_diff}</span> : null}
          </Fact>
        ) : null}
        {p.evidence_ids?.length ? (
          <Fact label="Căn cứ">
            <EvidenceRefs ids={p.evidence_ids} />
          </Fact>
        ) : null}
        <StaleDiagnosisFact incident={incident} p={p} />
        {/* Output thật của API server: luôn hiện khi Lỗi (người duyệt phải thấy vì sao), Đạt thì thu gọn. */}
        {p.dry_run?.output ? <DryRunOutput ok={p.dry_run.ok} output={p.dry_run.output} /> : null}
        <Fact label="Phạm vi ảnh hưởng">
          <BlastRadiusView p={p} />
        </Fact>
        <Fact label="Hoàn tác">{p.rollback || "—"}</Fact>
      </dl>
      {p.status === "draft" || p.status === "pending" ? (
        <DecisionRow incident={incident} p={p} onProposalChange={onProposalChange} onTab={onTab} />
      ) : null}
    </>
  );
}

function ApproveDetail({ incident, p, onProposalChange, onTab }: { incident: IncidentDetail; p: Proposal | null; onProposalChange: (p: Proposal) => void; onTab: OnTab }) {
  if (!p) return <p className="text-sm text-muted-foreground">Không có đề xuất cần duyệt.</p>;
  return (
    <>
      <p className="text-base">
        <span className="font-semibold text-primary">{actionSentence(p)}</span>
      </p>
      <dl className="rounded-xl border bg-card px-4">
        <Fact label="Gửi duyệt">{p.requester ? `${p.requester} · ${formatDateTime(p.submitted_at)}` : "Chưa gửi"}</Fact>
        <Fact label="Người duyệt">
          {p.approver ? `${p.approver} · ${formatDateTime(p.decided_at)}` : p.status === "pending" ? "Đang chờ Team Lead" : "—"}
        </Fact>
        <Fact label="Nếu duyệt">
          <BlastRadiusView p={p} detailed />
        </Fact>
        {p.action === "scale" ? (
          <Fact label="Số replica">
            <ReplicaFact p={p} />
          </Fact>
        ) : null}
        {p.comment ? <Fact label="Ghi chú">{p.comment}</Fact> : null}
        {p.reject_reason ? <Fact label="Lý do từ chối">{p.reject_reason}</Fact> : null}
        {p.status === "pending" ? (
          <Fact label="Hạn duyệt">
            <ExpiryCountdown p={p} />
          </Fact>
        ) : null}
      </dl>
      <p className="text-xs text-muted-foreground">Người duyệt phải là Team Lead và khác người gửi duyệt. Duyệt xong hệ thống kiểm tra lại rồi mới chạy.</p>
      {p.status === "draft" || p.status === "pending" || p.status === "expired" ? (
        <DecisionRow incident={incident} p={p} onProposalChange={onProposalChange} onTab={onTab} />
      ) : null}
    </>
  );
}

function RemediateDetail({
  incident,
  ctx,
  ctxError,
  p,
  onTab,
}: {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  p: Proposal | null;
  onTab: OnTab;
}) {
  if (ran(p)) return <Execution incident={incident} ctx={ctx} ctxError={ctxError} p={p} onTab={onTab} />;
  return (
    <>
      <p className="text-sm text-muted-foreground">
        {incident.status === "resolved" ? "Alert tự hết, không cần thao tác nào." : "Chưa có thao tác nào được chạy."}
      </p>
      <RecoveryRows ctx={ctx} ctxError={ctxError} />
    </>
  );
}

/** Các mốc lưu / review post-mortem trên timeline của incident (cũ → mới). */
const REVIEW_EVENT_KINDS = new Set([
  "postmortem_saved",
  "review_closed",
  "review_returned",
  "review_reopened",
  "review_waived",
  "review_required",
]);

function ReviewDetail({ incident, step, onTab }: { incident: IncidentDetail; step: ProgressStep; onTab: OnTab }) {
  const events = incident.timeline
    .filter((e) => REVIEW_EVENT_KINDS.has(e.kind))
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <ReviewStatusBadge status={reviewStatusOf(incident)} />
        {step.note ? <span className="text-sm text-muted-foreground">{step.note}</span> : null}
      </div>
      <p className="text-sm text-muted-foreground">
        Chỉ incident có HITL, kết thúc không êm, hoặc SEV0 / SEV1 kéo dài từ 15 phút mới cần post-mortem. SRE viết và lưu;
        Team Lead duyệt & đóng (khoá bản đó), trả lại kèm lý do, đóng sớm không cần post-mortem hoặc yêu cầu viết.
      </p>
      {events.length ? (
        <ul className="divide-y rounded-xl border bg-card">
          {events.map((e, i) => (
            <li key={`${e.at}-${i}`} className="flex gap-3 px-4 py-2.5 text-sm">
              <span className="w-12 shrink-0 text-xs text-muted-foreground tabular-nums" title={dateTimeTitle(e.at)}>
                {clock(e.at)}
              </span>
              <span className="min-w-0 wrap-break-word">{e.message}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <TabLink onClick={() => onTab("postmortem")} icon={ClipboardListIcon}>
          Mở post-mortem
        </TabLink>
      </div>
    </>
  );
}

function StepDetail({ step, ...props }: StageProps & { step: ProgressStepKey }) {
  const p = props.progress.proposal;
  switch (step) {
    case "detect":
      return <DetectDetail incident={props.incident} onTab={props.onTab} />;
    case "diagnose":
      return <DiagnoseDetail incident={props.incident} onTab={props.onTab} />;
    case "propose":
      return <ProposeDetail incident={props.incident} p={p} onProposalChange={props.onProposalChange} onTab={props.onTab} />;
    case "approve":
      return <ApproveDetail incident={props.incident} p={p} onProposalChange={props.onProposalChange} onTab={props.onTab} />;
    case "remediate":
      return <RemediateDetail incident={props.incident} ctx={props.ctx} ctxError={props.ctxError} p={p} onTab={props.onTab} />;
    case "review":
      return <ReviewDetail incident={props.incident} step={props.progress.steps.find((s) => s.key === "review")!} onTab={props.onTab} />;
  }
}

function StageCard({
  viewing,
  home,
  onBack,
  ...props
}: StageProps & { viewing: ProgressStepKey; home: ProgressStepKey; onBack: () => void }) {
  const step = props.progress.steps.find((s) => s.key === viewing)!;
  const isHome = viewing === home;
  const homeLabel = props.progress.focus ? "Bước hiện tại" : "Kết quả";
  return (
    // G5-36: không bọc card, nội dung nằm thẳng trên nền trang; mép trên tiêu đề thẳng mép trên card Tiến trình.
    <section aria-label={`${step.label}${isHome ? ` (${homeLabel.toLowerCase()})` : ""}`} aria-live="polite"
      data-tour="incident-stage"
      // Nút viền (outline) trong cột nội dung, kể cả nút của card Đề xuất dùng chung: nền theo card thay vì màu trang.
      className="min-w-0 space-y-4 [&_[data-slot=button].bg-background]:bg-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xl leading-8 font-semibold tracking-tight">
          {step.label}
          {isHome ? (
            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary">{homeLabel}</span>
          ) : null}
          {step.at ? <DateTime iso={step.at} className="text-sm font-normal tracking-normal text-muted-foreground tabular-nums" /> : null}
        </h2>
        {!isHome ? (
          <Button variant="ghost" size="sm" onClick={onBack}>
            <ArrowLeftIcon aria-hidden />
            Về {homeLabel.toLowerCase()}
          </Button>
        ) : null}
      </div>
      {isHome ? <CurrentStage {...props} /> : <StepDetail step={step.key} {...props} />}
    </section>
  );
}

// ---------------- ô hỏi nhanh ----------------

/**
 * Câu hỏi gửi vào khung Trợ lý AI (cùng phiên chat của incident); không chip gợi ý ở ô nhập (07/12, gợi ý chỉ còn ở
 * màn trống của khung chat). Nằm dính đáy cột nội dung ở chế độ NicoSight; nút "Khung chat" thay cho nút nổi "Hỏi trợ lý AI" ở chế độ đó.
 * Giao diện là `AskBar`, dùng chung với ô nhập của khung chat (G5-36).
 */
export function QuickAsk({
  onAsk,
  onOpenChat,
  chatOpen,
  chatButtonRef,
}: {
  onAsk: (q: string) => void;
  onOpenChat: () => void;
  chatOpen: boolean;
  chatButtonRef: Ref<HTMLButtonElement>;
}) {
  const [q, setQ] = useState("");
  return (
    <AskBar
      id="quick-ask"
      value={q}
      onChange={setQ}
      onSubmit={(text) => {
        onAsk(text);
        setQ("");
      }}
      chatOpen={chatOpen}
      onToggleChat={onOpenChat}
      chatButtonRef={chatButtonRef}
    />
  );
}

export function ProgressOverview({
  incident,
  ctx,
  ctxError = null,
  onProposalChange,
  onTab,
  quickAsk,
  quickAskHidden = false,
}: {
  incident: IncidentDetail;
  ctx: IncidentContext | null;
  /** Lỗi tải /context: báo tại chỗ thay vì ẩn dòng trước → sau. */
  ctxError?: ApiError | null;
  onProposalChange: (p: Proposal) => void;
  onTab: OnTab;
  /** Ô hỏi nhanh (QuickAsk) do trang truyền vào: đặt dính đáy, thẳng cột nội dung bên phải. */
  quickAsk?: ReactNode;
  /** Khung chat đang mở: ô hạ xuống, mờ đi, `inert` (vẫn dựng để giữ chữ đang gõ). */
  quickAskHidden?: boolean;
}) {
  const progress = incidentProgress(incident);
  const state = `${progress.steps.map((s) => s.state).join(",")}|${progress.proposal?.status ?? "-"}`;
  // Luôn có đúng một bước đang xem, card phải là nội dung của bước đó. Mặc định ("nhà"): bước hiện tại; incident đã
  // xong (không còn bước hiện tại) thì bước cuối đã đi qua. Bước chọn tay chỉ có hiệu lực khi tiến trình chưa đổi kể từ
  // lúc chọn: đổi → tự về bước hiện tại để không bỏ lỡ việc cần làm.
  // Bước Post-mortem / Review (G6-10) không làm "nhà": card phải mặc định vẫn là kết quả xử lý, bấm bước đó để xem review.
  const home = progress.focus ?? [...progress.steps].reverse().find((s) => s.key !== "review" && s.state !== "todo")!.key;
  const [picked, setPicked] = useState<{ key: ProgressStepKey; at: string } | null>(null);
  const viewing = picked && picked.at === state ? picked.key : home;
  const select = (k: ProgressStepKey) => setPicked(k === home ? null : { key: k, at: state });
  return (
    <div className="@container flex flex-1 flex-col gap-4">
      <div className="grid items-start gap-4 @[44rem]:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] @[44rem]:gap-6">
        <ProgressCard incident={incident} progress={progress} selected={viewing} onSelect={select} />
        <StageCard
          incident={incident}
          ctx={ctx}
          ctxError={ctxError}
          progress={progress}
          onProposalChange={onProposalChange}
          onTab={onTab}
          viewing={viewing}
          home={home}
          onBack={() => setPicked(null)}
        />
      </div>
      {/* Ô hỏi nhanh dính đáy màn hình, nằm trong cột nội dung bên phải (lùi đúng 22rem cột tiến trình + 1.5rem khe);
          hẹp (một cột) thì rộng hết. Nội dung ngắn thì mt-auto đẩy xuống đáy, dài thì sticky giữ trong tầm nhìn. */}
      {quickAsk ? (
        <div
          data-tour="incident-ask"
          inert={quickAskHidden}
          className={cn("sticky bottom-4 z-20 mt-auto @[44rem]:ml-[23.5rem]", askMotion(!quickAskHidden, "translate-y-8"))}
        >
          {quickAsk}
        </div>
      ) : null}
    </div>
  );
}
