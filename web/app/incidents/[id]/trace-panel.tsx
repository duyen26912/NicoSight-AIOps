"use client";

// Tab "Quá trình chẩn đoán" (G5-31): agent đã làm gì, theo thứ tự nào, vì sao ra kết luận (hoặc vì sao Không chắc).
// Các chặng dọc, thu gọn được: Alert → Incident (lấy từ incident của trang) · Evidence layer · Điều tra ReAct +
// checklist · RAG · Verifier · Self-consistency (chỉ khi chạy nhiều lần) · Đề xuất. Dữ liệu: GET /incidents/{id}/trace
// (G5-30), tải lại theo sự kiện diagnosis.step (hooks.ts). Chỉ xem: duyệt / từ chối vẫn ở tab Đề xuất.
import {
  ArrowUpRightIcon,
  ChevronRightIcon,
  CircleCheckIcon,
  CircleHelpIcon,
  CircleXIcon,
  CpuIcon,
  LoaderCircleIcon,
  RefreshCwIcon,
  RouteIcon,
  SparklesIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { BADGE_BASE, ConfidenceBadge, SeverityBadge } from "@/components/incident-badges";
import { DateTime } from "@/components/date-time";
import { ACTION_LABEL, UNCERTAIN_REASON_LABEL } from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RANK_METHOD_LABEL, STEP_STATUS_VI, TRACE_FORCED_VI, TRACE_STEP_VI } from "@/lib/i18n";
import type { AgentStep, AgentTrace, Confidence, IncidentDetail, ProposalAction, StepStatus, UncertainReason } from "@/lib/types";
import { cn } from "@/lib/utils";

import type { DetailTab } from "./detail-view";
import { EvidenceRefs, EvidenceText } from "./evidence-ref";
import { contextVersion, useIncidentTrace } from "./hooks";
import { LangfuseLink } from "./source-links";
import {
  alertGroup,
  argsSummary,
  buildRuns,
  buildStages,
  checklistsOf,
  formatCost,
  formatCostPrecise,
  formatDuration,
  formatTokens,
  parseVerdict,
  payloadText,
  ragDocuments,
  rankingTable,
  roundUsage,
  toolName,
  toolResult,
  traceCost,
  truncated,
  type ActorKind,
  type Checklist,
  type Round,
  type Run,
  type Stage,
} from "./trace";
import { verifierFromStep } from "./verifier";
import { ruleVerdict, VerifierRows } from "./verifier-box";

const TABLE_FRAME = "overflow-x-auto rounded-lg border";
const HEAD = "text-xs text-muted-foreground";

const STATUS_META: Record<StepStatus, { icon: typeof CircleCheckIcon; className: string }> = {
  running: { icon: LoaderCircleIcon, className: "animate-spin text-info" },
  ok: { icon: CircleCheckIcon, className: "text-success" },
  warning: { icon: TriangleAlertIcon, className: "text-warning" },
  error: { icon: CircleXIcon, className: "text-destructive" },
};

function StatusIcon({ status, className }: { status: StepStatus; className?: string }) {
  const meta = STATUS_META[status];
  return (
    <span className="inline-flex shrink-0" title={STEP_STATUS_VI[status]}>
      <meta.icon className={cn("size-4", meta.className, className)} aria-hidden />
      <span className="sr-only">{STEP_STATUS_VI[status]}</span>
    </span>
  );
}

/** Phân biệt bước code (deterministic) và bước LLM. */
function ActorBadge({ actor }: { actor: ActorKind }) {
  const llm = actor === "llm";
  const Icon = llm ? SparklesIcon : CpuIcon;
  return (
    <Badge variant="outline" className={cn(BADGE_BASE, llm ? "border-info/30 bg-info/10 text-info" : "text-muted-foreground")}>
      <Icon aria-hidden />
      {llm ? "LLM" : "Code"}
    </Badge>
  );
}

/** Input / output đầy đủ của một bước: JSON thu gọn, cuộn trong khung, không làm tràn layout. */
function Payload({ label, value }: { label: string; value: unknown }) {
  const text = payloadText(value);
  if (text === null) return null;
  const cut = truncated(value);
  return (
    <details className="group/payload min-w-0">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-link [&::-webkit-details-marker]:hidden">
        <ChevronRightIcon className="size-3.5 transition-transform group-open/payload:rotate-90" aria-hidden />
        {label}
      </summary>
      {cut ? (
        <p className="mt-1 text-xs text-muted-foreground">
          Đã cắt bớt{cut.chars ? `, bản đầy đủ ${formatTokens(cut.chars)} ký tự` : ""}.
        </p>
      ) : null}
      <pre className="mt-1 max-h-64 overflow-auto rounded-md border bg-muted/40 p-2 font-mono text-xs whitespace-pre-wrap [overflow-wrap:anywhere]">
        {text}
      </pre>
    </details>
  );
}

function Ids({ ids, empty = "Không có" }: { ids: string[]; empty?: string }) {
  if (!ids.length) return <span className="text-muted-foreground">{empty}</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {ids.map((id) => (
        <span key={id} className="rounded border bg-muted/40 px-1.5 py-0.5 font-mono text-xs [overflow-wrap:anywhere]">
          {id}
        </span>
      ))}
    </span>
  );
}

function TabLink({ tab, onTab, children }: { tab: DetailTab; onTab: (t: DetailTab) => void; children: ReactNode }) {
  return (
    <Button variant="link" size="sm" className="h-auto px-0 text-link" onClick={() => onTab(tab)}>
      {children}
      <ArrowUpRightIcon aria-hidden />
    </Button>
  );
}

// ---------------- Chặng 1: Alert → Incident ----------------

function AlertStage({ incident, onTab }: { incident: IncidentDetail; onTab: (t: DetailTab) => void }) {
  const group = alertGroup(incident.alerts);
  if (!group.alerts.length) return <p className="text-sm text-muted-foreground">Incident này không kèm alert.</p>;
  return (
    <div className="space-y-2">
      <p className="text-sm">
        Gộp <span className="font-semibold tabular-nums">{group.alerts.length}</span> alert trên{" "}
        <span className="font-semibold tabular-nums">{group.services.length}</span> service
        {group.alerts.length > 1 ? ` trong ${formatDuration(group.windowMs)}` : ""} thành một incident.
      </p>
      <ul className="divide-y rounded-lg border">
        {group.alerts.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm">
            <SeverityBadge severity={a.severity} />
            <span className="font-medium wrap-break-word">{a.name}</span>
            <span className="font-mono text-xs">{a.service ?? "—"}</span>
            <DateTime iso={a.starts_at} className="ml-auto text-xs text-muted-foreground tabular-nums" />
          </li>
        ))}
      </ul>
      <TabLink tab="alerts" onTab={onTab}>
        Xem bảng alert
      </TabLink>
    </div>
  );
}

// ---------------- Chặng 2: Evidence layer ----------------

function StepRow({ step, label }: { step: AgentStep; label: string }) {
  return (
    <li className="space-y-1 px-3 py-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusIcon status={step.status} />
        <span className="font-medium">{label}</span>
        <span className="ml-auto text-xs text-muted-foreground tabular-nums">{formatDuration(step.duration_ms)}</span>
      </div>
      {step.status_message ? <p className="text-xs text-destructive wrap-break-word">{step.status_message}</p> : null}
      <div className="flex flex-col gap-1">
        <Payload label="Xem đầu vào" value={step.input} />
        <Payload label="Xem kết quả" value={step.output} />
      </div>
    </li>
  );
}

function EvidenceStage({ steps }: { steps: AgentStep[] }) {
  const table = rankingTable(steps);
  return (
    <div className="space-y-3">
      {table.rows.length ? (
        <div className={TABLE_FRAME}>
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/60 hover:bg-muted/60">
                <TableHead className={cn(HEAD, "w-14 pl-3")}>Hạng</TableHead>
                <TableHead className={HEAD}>Service nghi ngờ</TableHead>
                {table.methods.map((m) => (
                  <TableHead key={m} className={cn(HEAD, "text-right")}>
                    {RANK_METHOD_LABEL[m] ?? m}
                  </TableHead>
                ))}
                <TableHead className={cn(HEAD, "pr-3 text-right")}>Điểm gộp</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {table.rows.map((r) => (
                <TableRow key={r.service}>
                  <TableCell className="pl-3 tabular-nums">{r.rank}</TableCell>
                  <TableCell className="font-mono text-sm">{r.service}</TableCell>
                  {table.methods.map((m) => (
                    <TableCell key={m} className="text-right tabular-nums">
                      {r.perMethod[m]?.toFixed(2) ?? "—"}
                    </TableCell>
                  ))}
                  <TableCell className="pr-3 text-right font-medium tabular-nums">{r.score?.toFixed(2) ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : null}
      <ul className="divide-y rounded-lg border">
        {steps.map((s) => (
          <StepRow key={s.seq} step={s} label={TRACE_STEP_VI[s.name] ?? s.name} />
        ))}
      </ul>
    </div>
  );
}

// ---------------- Chặng 3: Điều tra ReAct + checklist ----------------

function ToolRow({ step }: { step: AgentStep }) {
  const result = toolResult(step);
  const status: StepStatus = step.status === "running" ? "running" : result.ok ? "ok" : "error";
  const args = argsSummary(step.input);
  return (
    <li className={cn("space-y-1 rounded-md border p-2", status === "error" && "border-destructive/40 bg-destructive/5")}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusIcon status={status} />
        <span className="font-mono text-xs font-semibold">{toolName(step)}</span>
        {args ? <span className="min-w-0 font-mono text-xs text-muted-foreground [overflow-wrap:anywhere]">{args}</span> : null}
        <span className="ml-auto text-xs text-muted-foreground tabular-nums">{formatDuration(step.duration_ms)}</span>
      </div>
      {!result.ok ? (
        <p className="text-xs text-destructive wrap-break-word">{result.error ?? "Tool trả lỗi"}</p>
      ) : step.status !== "running" ? (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-muted-foreground">Bằng chứng thu được:</span>
          {/* Id bằng chứng bấm được (G6-17); id tool thu mà không được giữ thì mờ, không gạch. Tài liệu RAG giữ chữ. */}
          {result.evidenceIds.length ? <EvidenceRefs ids={result.evidenceIds} missing="muted" /> : null}
          {result.references.length || !result.evidenceIds.length ? <Ids ids={result.references} /> : null}
        </div>
      ) : null}
      {/* G6-17: đúng chữ LLM đọc (phần đầu); trước đây trace chỉ có id, không thấy tool trả gì. */}
      <Payload label="Xem nội dung tool trả về (LLM đọc)" value={result.content} />
      <Payload label="Xem chi tiết" value={step.output} />
    </li>
  );
}

function RoundCard({ round }: { round: Round }) {
  const { tokens, cost } = roundUsage(round);
  const { thought, rootCause, faultType, toolCalls } = round.reply;
  const running = round.step.status === "running";
  return (
    <li className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <StatusIcon status={round.step.status} />
        <span className="font-semibold">Vòng {round.number}</span>
        {round.forced ? (
          <Badge variant="outline" className={cn(BADGE_BASE, "border-warning/40 bg-warning/10 text-warning")}>
            Ép kết luận: {TRACE_FORCED_VI[round.forced] ?? round.forced}
          </Badge>
        ) : null}
        <span className="ml-auto flex flex-wrap gap-x-3 text-xs text-muted-foreground tabular-nums">
          <span>{formatDuration(round.step.duration_ms)}</span>
          {round.llm.length ? (
            <>
              <span>{formatTokens(tokens)} token</span>
              <span>{formatCost(cost)}</span>
            </>
          ) : null}
        </span>
      </div>
      {thought ? <p className="text-sm leading-relaxed wrap-break-word">{thought}</p> : null}
      {rootCause ? (
        <p className="text-sm">
          <span className="text-muted-foreground">Kết luận đưa ra:</span> <span className="font-mono font-semibold">{rootCause}</span>
          {faultType ? <span className="text-muted-foreground"> (loại lỗi {faultType})</span> : null}
        </p>
      ) : null}
      {round.tools.length ? (
        <ul className="space-y-1.5">
          {round.tools.map((t) => (
            <ToolRow key={t.seq} step={t} />
          ))}
        </ul>
      ) : toolCalls.length ? (
        <p className="text-xs text-muted-foreground">
          {running ? "Đang gọi tool" : "Đòi gọi tool nhưng không chạy"}: <span className="font-mono">{toolCalls.join(", ")}</span>
        </p>
      ) : null}
      {round.llm.map((s) => (
        <Payload key={s.seq} label="Xem câu trả lời đầy đủ của LLM" value={s.output} />
      ))}
    </li>
  );
}

function ChecklistCard({ checklist, round, attempt }: { checklist: Checklist; round: number; attempt: number }) {
  const passed = checklist.accepted && !checklist.missing.length;
  const verdict = passed ? "Đạt" : checklist.accepted ? "Nhận dù chưa đạt" : "Trả lại";
  return (
    <li className={cn("rounded-lg border p-3", !passed && "border-warning/50 bg-warning/5")}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusIcon status={passed ? "ok" : "warning"} />
        <span className="font-semibold">Lần xét {attempt}</span>
        <span className="text-xs text-muted-foreground">vòng {round}</span>
        <span className={cn("ml-auto text-xs font-medium", passed ? "text-success" : "text-warning")}>{verdict}</span>
      </div>
      <ul className="mt-2 space-y-1.5">
        {checklist.items.map((item) => {
          const Icon = item.ok === null ? CircleHelpIcon : item.ok ? CircleCheckIcon : CircleXIcon;
          return (
            <li key={item.key} className="flex gap-2 text-sm">
              <Icon
                className={cn("mt-0.5 size-4 shrink-0", item.ok === null ? "text-muted-foreground" : item.ok ? "text-success" : "text-destructive")}
                aria-label={item.ok === null ? "Không rõ" : item.ok ? "Đạt" : "Chưa đạt"}
              />
              <span className="min-w-0">
                {item.label}
                <span className="block text-xs text-muted-foreground wrap-break-word">
                  <EvidenceText text={item.detail} />
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      {checklist.forced ? (
        <p className="mt-2 text-xs text-muted-foreground">Ép kết luận: {TRACE_FORCED_VI[checklist.forced] ?? checklist.forced}.</p>
      ) : null}
      {checklist.missing.length ? (
        <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
          {checklist.missing.map((m) => (
            <li key={m} className="wrap-break-word">
              <EvidenceText text={m} />
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

function RunBlock({ run, many }: { run: Run; many: boolean }) {
  const checklists = checklistsOf(run);
  const roundOf = new Map(run.rounds.flatMap((r) => (r.checklist ? [[r.checklist.step.seq, r.number] as const] : [])));
  return (
    <div className="space-y-2">
      {many ? <p className="text-sm font-semibold">Lần chạy {run.index + 1}</p> : null}
      {run.step?.status_message ? <p className="text-sm text-destructive wrap-break-word">{run.step.status_message}</p> : null}
      <div className="grid gap-3 @4xl:grid-cols-[minmax(0,1fr)_20rem]">
        <section className="min-w-0 space-y-2">
          <h4 className="text-sm font-semibold text-foreground">Các vòng điều tra</h4>
          {run.rounds.length ? (
            <ol className="space-y-2">
              {run.rounds.map((r) => (
                <RoundCard key={r.step.seq} round={r} />
              ))}
            </ol>
          ) : (
            <p className="text-xs text-muted-foreground">Chưa có vòng nào.</p>
          )}
        </section>
        <section className="min-w-0 space-y-2">
          <h4 className="text-sm font-semibold text-foreground">Checklist kết luận</h4>
          {checklists.length ? (
            <ol className="space-y-2">
              {checklists.map((c, i) => (
                <ChecklistCard key={c.step.seq} checklist={c} attempt={i + 1} round={roundOf.get(c.step.seq) ?? i + 1} />
              ))}
            </ol>
          ) : (
            <p className="text-xs text-muted-foreground">Checklist được xét khi agent đưa ra kết luận.</p>
          )}
        </section>
      </div>
    </div>
  );
}

function InvestigateStage({ steps }: { steps: AgentStep[] }) {
  const runs = buildRuns(steps);
  return (
    <div className="space-y-4">
      {runs.map((run) => (
        <RunBlock key={run.step?.seq ?? run.index} run={run} many={runs.length > 1} />
      ))}
      <MissingVerifyNote steps={steps} />
    </div>
  );
}

// ---------------- Chặng 4 → 7 ----------------

function RagStage({ steps, onTab }: { steps: AgentStep[]; onTab: (t: DetailTab) => void }) {
  const documents = ragDocuments(steps);
  return (
    <div className="space-y-3">
      <div className="space-y-1 text-sm">
        <p className="text-muted-foreground">Tài liệu tra được</p>
        <Ids ids={documents} empty="Không tra được tài liệu nào" />
      </div>
      <ul className="divide-y rounded-lg border">
        {steps.map((s) => (
          <StepRow key={s.seq} step={s} label={TRACE_STEP_VI[s.name] ?? s.name} />
        ))}
      </ul>
      <TabLink tab="sources" onTab={onTab}>
        Xem nguồn tham khảo
      </TabLink>
    </div>
  );
}

function VerdictRow({ label, reason, children }: { label: string; reason?: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 px-3 py-2 sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-3">
      <dt>
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        {reason ? <span className="block text-xs text-muted-foreground/80">{reason}</span> : null}
      </dt>
      <dd className="min-w-0 text-sm font-medium text-foreground">{children}</dd>
    </div>
  );
}

const isConfidence = (c: string): c is Confidence => c === "high" || c === "medium" || c === "uncertain";

function VerifyStage({ steps, onTab }: { steps: AgentStep[]; onTab: (t: DetailTab) => void }) {
  return (
    <div className="space-y-3">
      {steps.map((s) => {
        const v = parseVerdict(s);
        // G6-17 (chủ đề B): cùng hộp với tab Phân tích AI; nguồn được tính, lý do bỏ ID, cạnh bị bác.
        const view = verifierFromStep(s.output);
        const rule = ruleVerdict(view);
        const reasonText = v.uncertainReason
          ? (UNCERTAIN_REASON_LABEL[v.uncertainReason as UncertainReason] ?? v.uncertainReason)
          : null;
        // Kết quả luật chỉ hiện thêm khi khác lý do uncertain (vd. đạt luật nhưng vượt trần chi phí).
        const showRule = rule !== null && rule.text !== reasonText;
        return (
          <div key={s.seq} className="space-y-2">
            {v.confidence || reasonText || showRule ? (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                {v.confidence && isConfidence(v.confidence) ? <ConfidenceBadge confidence={v.confidence} /> : null}
                {reasonText ? <span className="text-warning">{reasonText}</span> : null}
                {showRule && rule ? (
                  <span className={cn("text-xs", rule.ok ? "text-success" : "text-warning")}>Luật Verifier: {rule.text}</span>
                ) : null}
              </div>
            ) : null}
            {s.status === "running" ? null : (
              <VerifierRows
                view={view}
                extra={
                  <VerdictRow label="Trích dẫn được giữ">
                    <Ids ids={v.citations} />
                  </VerdictRow>
                }
              />
            )}
            <Payload label="Xem chi tiết" value={s.output} />
          </div>
        );
      })}
      <TabLink tab="evidence" onTab={onTab}>
        Xem bằng chứng
      </TabLink>
    </div>
  );
}

/** Chẩn đoán dừng trước Verifier (timeout / lỗi ở bước điều tra): nói rõ thay vì để chặng Verifier biến mất. */
function MissingVerifyNote({ steps }: { steps: AgentStep[] }) {
  const failed = steps.find((s) => s.name === "investigate" && s.status === "error");
  if (!failed) return null;
  return (
    <p className="text-sm text-muted-foreground">
      Verifier không chạy: chẩn đoán dừng ở bước điều tra
      {failed.status_message ? <span className="text-destructive"> ({failed.status_message})</span> : null}. Kết quả là Không
      chắc, không có đề xuất.
    </p>
  );
}

function ConsensusStage({ steps, incident, latest }: { steps: AgentStep[]; incident: IncidentDetail; latest: boolean }) {
  const runs = buildRuns(steps);
  const conclusion = latest ? incident.rca : null;
  return (
    <div className="space-y-3">
      <div className={TABLE_FRAME}>
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/60 hover:bg-muted/60">
              <TableHead className={cn(HEAD, "w-24 pl-3")}>Lần chạy</TableHead>
              <TableHead className={HEAD}>Root cause</TableHead>
              <TableHead className={cn(HEAD, "pr-3")}>Thứ tự nghi ngờ</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((r) => (
              <TableRow key={r.step?.seq ?? r.index}>
                <TableCell className="pl-3 tabular-nums">{r.index + 1}</TableCell>
                <TableCell className="font-mono text-sm">{r.rootCause ?? "—"}</TableCell>
                <TableCell className="pr-3 font-mono text-xs whitespace-normal">{r.ranking.join(", ") || "—"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {conclusion ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">Kết luận sau gộp (Borda):</span>
          <span className="font-mono font-semibold">{conclusion.root_cause ?? "—"}</span>
          <ConfidenceBadge confidence={conclusion.confidence} />
        </div>
      ) : null}
    </div>
  );
}

function ProposeStage({ steps, onTab }: { steps: AgentStep[]; onTab: (t: DetailTab) => void }) {
  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-lg border">
        {steps.map((s) => {
          const input = (s.input ?? {}) as { action?: string; target?: string; rationale?: string };
          const action = input.action ? (ACTION_LABEL[input.action as ProposalAction] ?? input.action) : "Đề xuất";
          return <StepRow key={s.seq} step={s} label={input.target ? `${action} ${input.target}` : action} />;
        })}
      </ul>
      <p className="text-xs text-muted-foreground">Gửi duyệt, duyệt hoặc từ chối thực hiện ở tab Đề xuất.</p>
      <TabLink tab="proposals" onTab={onTab}>
        Mở đề xuất
      </TabLink>
    </div>
  );
}

// ---------------- Khung chặng ----------------

function StageBlock({ stage, index, last, children }: { stage: Stage; index: number; last: boolean; children: ReactNode }) {
  return (
    <li className="relative flex gap-3">
      <div className="flex flex-col items-center">
        <span
          className="flex size-7 shrink-0 items-center justify-center rounded-full border bg-card text-xs font-semibold tabular-nums"
          aria-hidden
        >
          {index}
        </span>
        {last ? null : <span className="w-px flex-1 bg-border" aria-hidden />}
      </div>
      {/* `open` không đổi giữa các lần tải lại nên người dùng thu gọn thì vẫn thu gọn. */}
      <details open className={cn("group/stage min-w-0 flex-1", !last && "pb-5")}>
        <summary className="flex min-h-7 cursor-pointer list-none flex-wrap items-center gap-2 rounded-md focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none [&::-webkit-details-marker]:hidden">
          <ChevronRightIcon className="size-4 text-muted-foreground transition-transform group-open/stage:rotate-90" aria-hidden />
          <h3 className="text-base font-semibold tracking-tight text-foreground">{stage.title}</h3>
          <ActorBadge actor={stage.actor} />
          <StatusIcon status={stage.status} />
          {stage.durationMs !== null ? (
            <span className="ml-auto text-xs text-muted-foreground tabular-nums">{formatDuration(stage.durationMs)}</span>
          ) : null}
        </summary>
        <div className="@container mt-3">{children}</div>
      </details>
    </li>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-base font-semibold text-foreground tabular-nums wrap-break-word">{children}</dd>
    </div>
  );
}

/** G6-17: chi phí gồm embedding RAG (khớp rca.cost_usd), so với trần / incident mà Verifier đã áp. */
function TraceCostFact({ trace }: { trace: AgentTrace }) {
  const cost = traceCost(trace);
  return (
    <span title={cost.detail}>
      {formatCostPrecise(cost.total)}
      {cost.budget !== null ? <span className="font-normal text-muted-foreground"> / trần {formatCostPrecise(cost.budget)}</span> : null}
      {cost.embedding > 0 ? (
        <span className="block text-xs font-normal text-muted-foreground">
          LLM {formatCostPrecise(cost.llm)} + embedding {formatCostPrecise(cost.embedding)}
        </span>
      ) : null}
    </span>
  );
}

function TraceHeader({
  trace,
  onGeneration,
}: {
  trace: AgentTrace;
  onGeneration: (g: number | null) => void;
}) {
  const runs = buildRuns(trace.steps);
  const rounds = runs.reduce((n, r) => n + r.rounds.length, 0);
  const models = [...new Set(trace.steps.flatMap((s) => (s.model ? [s.model] : [])))];
  const latest = trace.generations.at(-1);
  return (
    <header className="space-y-3 border-b p-4">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
            <RouteIcon className="size-4 shrink-0 text-primary" aria-hidden />
            Quá trình chẩn đoán
          </h3>
          {trace.status === "running" ? (
            <p className="mt-0.5 flex items-center gap-1.5 text-xs font-medium text-info" role="status">
              <LoaderCircleIcon className="size-3.5 animate-spin" aria-hidden />
              Agent đang chẩn đoán, các bước tự hiện thêm
            </p>
          ) : trace.started_at ? (
            <p className="mt-0.5 text-xs text-muted-foreground">
              Chẩn đoán lúc <DateTime iso={trace.started_at} className="font-medium text-foreground tabular-nums" />
            </p>
          ) : null}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {trace.generations.length > 1 ? (
            <div role="group" aria-label="Lần chẩn đoán" className="flex flex-wrap rounded-lg bg-muted p-1">
              {trace.generations.map((g) => (
                <button
                  key={g}
                  type="button"
                  aria-pressed={trace.generation === g}
                  onClick={() => onGeneration(g === latest ? null : g)}
                  className={cn(
                    "h-6 cursor-pointer rounded-md px-2.5 text-xs font-medium focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                    trace.generation === g ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  Lần {g}
                </button>
              ))}
            </div>
          ) : null}
          <LangfuseLink url={trace.trace_url} />
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-3 @xl:grid-cols-3 @4xl:grid-cols-6">
        <Fact label="Tổng thời gian">{trace.status === "running" ? "Đang chạy" : formatDuration(trace.duration_ms)}</Fact>
        <Fact label="Chi phí">
          <TraceCostFact trace={trace} />
        </Fact>
        <Fact label="Token">{formatTokens(trace.tokens)}</Fact>
        <Fact label="Số vòng">{rounds}</Fact>
        <Fact label="Lời gọi LLM / tool">
          {trace.llm_calls} / {trace.tool_calls}
        </Fact>
        <Fact label="Model">
          <span className="font-mono">{models.join(", ") || "—"}</span>
        </Fact>
      </dl>
      {trace.storage === "memory" ? (
        <p className="text-xs text-muted-foreground">Backend đang giữ các bước trong bộ nhớ: khởi động lại là mất.</p>
      ) : null}
    </header>
  );
}

// ---------------- Panel ----------------

export function TracePanel({ incident, onTab }: { incident: IncidentDetail; onTab: (t: DetailTab) => void }) {
  const [generation, setGeneration] = useState<number | null>(null);
  const { data, error, loading, reload } = useIncidentTrace(incident, generation, contextVersion(incident));

  const retry = (
    <Button variant="outline" size="sm" onClick={reload} disabled={loading}>
      <RefreshCwIcon className={cn(loading && "animate-spin")} aria-hidden />
      Thử lại
    </Button>
  );

  if (!data) {
    if (loading) {
      return (
        <div className="space-y-3 p-4" aria-busy>
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      );
    }
    // Trang đã tải được incident nên 404 / 501 ở đây nghĩa là backend chưa có endpoint trace (trước G5-30).
    const notReady = error?.status === 404 || error?.status === 501;
    return (
      <EmptyState icon={TriangleAlertIcon} className="px-4" action={retry}>
        {notReady
          ? "Quá trình chẩn đoán chưa sẵn sàng: backend chưa hỗ trợ tính năng này."
          : `Không tải được quá trình chẩn đoán: ${error?.message ?? "lỗi không xác định"}`}
      </EmptyState>
    );
  }

  if (!data.steps.length) {
    const waiting = data.status === "running" || incident.status === "new" || incident.status === "diagnosing";
    return (
      <EmptyState icon={waiting ? LoaderCircleIcon : RouteIcon} className="px-4">
        {waiting
          ? "Đang chờ bước chẩn đoán đầu tiên. Các bước sẽ tự hiện khi agent chạy."
          : incident.rca
            ? "Incident này chẩn đoán trước khi có tính năng trace nên không có các bước."
            : "Incident này chưa được chẩn đoán."}
      </EmptyState>
    );
  }

  const stages = buildStages(data);
  const latest = data.generation === data.generations.at(-1);

  const body = (stage: Stage) => {
    switch (stage.key) {
      case "alert":
        return <AlertStage incident={incident} onTab={onTab} />;
      case "evidence":
        return <EvidenceStage steps={stage.steps} />;
      case "investigate":
        return <InvestigateStage steps={stage.steps} />;
      case "rag":
        return <RagStage steps={stage.steps} onTab={onTab} />;
      case "verify":
        return <VerifyStage steps={stage.steps} onTab={onTab} />;
      case "consensus":
        // Kết luận sau gộp chỉ có ở lần mới nhất đã chạy xong (rca của incident).
        return <ConsensusStage steps={stage.steps} incident={incident} latest={latest && data.status !== "running"} />;
      case "propose":
        return <ProposeStage steps={stage.steps} onTab={onTab} />;
      default:
        return (
          <ul className="divide-y rounded-lg border">
            {stage.steps.map((s) => (
              <StepRow key={s.seq} step={s} label={s.name} />
            ))}
          </ul>
        );
    }
  };

  return (
    <div className="@container">
      <TraceHeader trace={data} onGeneration={setGeneration} />
      {error ? (
        <div className="flex flex-wrap items-center gap-2 border-b bg-warning/5 px-4 py-2 text-sm text-warning" role="alert">
          Không tải lại được, đang hiện dữ liệu cũ: {error.message}
          <span className="ml-auto">{retry}</span>
        </div>
      ) : null}
      <ol className="p-4">
        {stages.map((stage, i) => (
          <StageBlock key={`${data.generation}-${stage.key}`} stage={stage} index={i + 1} last={i === stages.length - 1}>
            {body(stage)}
          </StageBlock>
        ))}
      </ol>
    </div>
  );
}
