"use client";

// Trang Đánh giá (G5-45, PRD §9): chứng minh agent hơn baseline trên RCAEval bằng số tin được — cùng dữ liệu, cùng
// cách chấm, CI 95%, McNemar p — và luôn so với baseline MẠNH NHẤT. Chỉ đọc: GET /eval/summary.
// Có số Test thì Test là số chính; chưa có thì hiện Dev kèm nhãn "Số phát triển".
import {
  CircleHelpIcon,
  FileSearchIcon,
  GitBranchIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
  TimerIcon,
  TriangleAlertIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { PageHeader } from "@/components/page-header";
import { PageTourButton } from "@/components/page-tour-button";
import { usePageTour } from "@/components/product-tour";
import { StatCard } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { BenchRun, EvalSummary, LevelScore, SplitKind, TrackSection } from "@/lib/types";
import { cn } from "@/lib/utils";

import { FaultChart, HeroChart } from "./charts";
import {
  ablation,
  ALPHA,
  faultRows,
  formatCi,
  formatCreated,
  formatDate,
  formatP,
  formatPct,
  formatScore,
  formatSeconds,
  formatUsd,
  generalization,
  headline,
  heroBars,
  KIND_LABEL,
  LEVEL_LABEL,
  methodLabel,
  pairedTest,
  primarySplit,
  splitLabel,
  strongestBaseline,
  tableRuns,
  TARGET,
  uncertainCount,
  type Headline,
} from "./display";
import { useEvalSummary } from "./use-eval";

export function EvalView() {
  const { data, error, loading, fetching, updatedAt, pollMs, refresh } = useEvalSummary();
  usePageTour("eval", data !== null);
  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Đánh giá"
        description={
          <MetaLine>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
          </MetaLine>
        }
        actions={
          <>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={loading}>
              <RefreshCwIcon className={cn(loading && "animate-spin")} aria-hidden />
              Làm mới
            </Button>
            <PageTourButton tour="eval" />
          </>
        }
      />
      {error ? (
        <ErrorBanner
          error={error}
          what="số đánh giá"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}
      {loading ? <Loading /> : null}
      {data ? <Content data={data} /> : null}
    </main>
  );
}

function Loading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Đang tải số đánh giá">
      <Skeleton className="h-96 rounded-xl" />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-30 rounded-xl" />
        ))}
      </div>
    </div>
  );
}

export function KindBadge({ kind }: { kind: SplitKind }) {
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center rounded-full border px-2 text-xs font-medium whitespace-nowrap",
        kind === "report" ? "border-success/40 bg-success/10 text-success" : "border-warning/40 bg-warning/10 text-warning",
      )}
      title={
        kind === "report"
          ? "Test / Generalization / đợt live b2 / Track B: đo trên bản freeze, dùng làm số cuối"
          : "Train / Dev / đợt live b1: dùng để chỉnh agent, chưa phải số cuối"
      }
    >
      {KIND_LABEL[kind]}
    </span>
  );
}

function SectionTitle({ children, kind }: { children: ReactNode; kind?: SplitKind }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <h2 className="text-lg font-semibold tracking-tight">{children}</h2>
      {kind ? <KindBadge kind={kind} /> : null}
    </div>
  );
}

function Note({ children, tone = "warning" }: { children: ReactNode; tone?: "warning" | "info" }) {
  return (
    <div
      role="note"
      className={cn(
        "flex items-start gap-2 rounded-lg border px-3 py-2 text-sm",
        tone === "warning" ? "border-warning/30 bg-warning/10" : "border-info/30 bg-info/5",
      )}
    >
      {tone === "warning" ? (
        <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      ) : (
        <CircleHelpIcon className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
      )}
      <span>{children}</span>
    </div>
  );
}

function Content({ data }: { data: EvalSummary }) {
  const split = primarySplit(data);
  const head = headline(data, split);
  if (!head) {
    return (
      <Card>
        <EmptyState icon={FileSearchIcon}>Chưa có lần chạy agent đủ split nào trong eval/results/dashboard.json.</EmptyState>
      </Card>
    );
  }
  return (
    <>
      <Hero data={data} head={head} />
      <Beyond data={data} head={head} />
      <Outside data={data} />
      <FullTable data={data} />
      <p className="text-xs text-muted-foreground">
        Nguồn: <code className="font-mono">eval/results/dashboard.json</code> sinh bởi{" "}
        <code className="font-mono">{data.generated_by}</code> từ lần chạy đủ split mới nhất của mỗi (split, phương pháp)
        trong <code className="font-mono">eval/predictions/</code>; lần chạy bench mới nhất {formatCreated(data.generated_at)}.
      </p>
    </>
  );
}

// ---------------- 1. Hero ----------------
function Hero({ data, head }: { data: EvalSummary; head: Headline }) {
  const { bars, missing } = heroBars(data, head.split);
  const target = data.target_service_fault_ac1;
  const a = head.agent.service_fault;
  const b = head.baseline?.service_fault;
  return (
    <section aria-labelledby="eval-hero" data-tour="eval-hero" className="space-y-3">
      <SectionTitle kind={head.kind}>
        <span id="eval-hero">Agent so với baseline trên {splitLabel(head.split)}</span>
      </SectionTitle>
      <Card>
        <CardHeader>
          <CardTitle className="text-base leading-relaxed font-medium">{head.sentence}</CardTitle>
          <CardDescription>
            Cùng {head.agent.n} case, cùng máy chấm RCAEval; cột lỗi là CI 95% bootstrap. McNemar exact ghép cặp
            theo từng case (AC@1, cả hai mức) với lần chạy baseline cùng split; baseline mạnh nhất = AC@1 service cao
            nhất trong các baseline.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <HeroChart bars={bars} target={target} />
          {missing.length ? (
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              Chưa chạy trên {splitLabel(head.split)}:
              {missing.map((m) => (
                <span key={m} className="rounded-full border border-dashed px-2 py-0.5">
                  {methodLabel(m)} · chưa chạy
                </span>
              ))}
            </p>
          ) : null}
          {a ? (
            <p className="text-sm">
              AC@1 service + fault type: agent <Num>{formatScore(a.ac1)}</Num> {formatCi(a.ac1_ci95)}
              {b && head.baseline ? (
                <>
                  {" "}
                  so với <Num>{formatScore(b.ac1)}</Num> {formatCi(b.ac1_ci95)} của {methodLabel(head.baseline.method)}
                </>
              ) : null}
              ; mục tiêu PRD ≥ {target.toFixed(2)}:{" "}
              <span className={cn("font-medium", a.ac1 >= target ? "text-success" : "text-critical")}>
                {a.ac1 >= target ? "đạt" : "chưa đạt"}
              </span>
              {a.ac1_ci95 && a.ac1 >= target && a.ac1_ci95[0] < target ? " (cận dưới CI còn dưới mục tiêu)" : ""}.
            </p>
          ) : null}
          {head.primary.test && !head.significant ? (
            <Note>
              {LEVEL_LABEL[head.primary.level]}: p = {formatP(head.primary.test.p)} so với{" "}
              {methodLabel(head.baseline!.method)}, chưa có ý nghĩa thống kê (p ≥ {ALPHA}). Với {head.agent.n} case, chỉ{" "}
              {head.primary.test.agent_only + head.primary.test.baseline_only} case hai bên khác nhau; cần số Test để kết
              luận.
            </Note>
          ) : null}
          {head.weak.length ? (
            <Note tone="info">
              Không dùng {head.weak.map((w) => `${methodLabel(w.method)} (${formatScore(w.service?.ac1)})`).join(", ")} làm
              mốc so chính: các bản này chuẩn bị dữ liệu đúng như <code className="font-mono">main.py</code> của RCAEval và
              cho AC@1 service rất thấp trên bộ dữ liệu này. Mốc so chính là baseline mạnh nhất:{" "}
              {methodLabel(head.baseline!.method)}.
            </Note>
          ) : null}
          <RunMeta runs={[head.agent, ...(head.baseline ? [head.baseline] : [])]} />
        </CardContent>
      </Card>
    </section>
  );
}

function Num({ children }: { children: ReactNode }) {
  return <span className="font-mono font-medium tabular-nums">{children}</span>;
}

function RunMeta({ runs }: { runs: BenchRun[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {runs.map((r) => (
        <li key={r.method} className="flex items-center gap-1">
          <GitBranchIcon className="size-3.5" aria-hidden />
          {methodLabel(r.method)}: <code className="font-mono">{r.git ?? "?"}</code>, chạy {formatCreated(r.created)}
          {r.errors ? <span className="text-critical">, {r.errors} case lỗi</span> : null}
        </li>
      ))}
    </ul>
  );
}

// ---------------- 2. Điều baseline không cung cấp ----------------
function Beyond({ data, head }: { data: EvalSummary; head: Headline }) {
  const q = head.agent.agent;
  const abl = ablation(data, head.split);
  const baseline = strongestBaseline(data, head.split);
  const rows = faultRows(head.agent, baseline);
  return (
    <section aria-labelledby="eval-beyond" data-tour="eval-beyond" className="space-y-3">
      <SectionTitle kind={head.kind}>
        <span id="eval-beyond">Điều baseline không cung cấp</span>
      </SectionTitle>
      <p className="text-sm text-muted-foreground">
        Baseline thống kê (BARO, MM-BARO) chỉ trả một danh sách xếp hạng. Agent trả thêm bằng chứng có nguồn, đường lan truyền, và biết
        nói &quot;Uncertain&quot; khi thiếu bằng chứng.
      </p>
      {q ? (
        <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
          <StatCard
            label="Grounding"
            value={formatPct(q.grounding_mean)}
            hint={`Tỷ lệ bằng chứng agent trích dẫn vượt qua bước kiểm chứng, lấy trung bình trên các case. Mục tiêu ≥ ${formatPct(TARGET.grounding)}.`}
          />
          <StatCard
            label="Path hợp lệ"
            value={formatPct(q.path_valid_rate)}
            hint={`Tỷ lệ kết quả hợp lệ có đường lan truyền lỗi khớp với sơ đồ service. Mục tiêu ≥ ${formatPct(TARGET.path)}.`}
          />
          <StatCard
            label="Tỉ lệ Uncertain"
            value={formatPct(q.uncertain_rate)}
            hint={`Tỷ lệ case agent kết luận Uncertain (chưa đủ bằng chứng). ${uncertainCount(q)}/${q.n} case giao lại SRE.`}
          />
          <StatCard
            label="Chi phí LLM p50"
            value={formatUsd(q.cost_usd_p50)}
            hint={`Chi phí model cho một case, p50 là mức giữa. p90 (90% số case thấp hơn mức này): ${formatUsd(q.cost_usd_p90)}. Mục tiêu p50 ≤ $0.10.`}
          />
          <StatCard
            label="Thời gian p50"
            value={formatSeconds(q.elapsed_s_p50)}
            hint={`Thời gian agent chạy một case trên dữ liệu phát lại (replay), p50 là mức giữa. p90: ${formatSeconds(q.elapsed_s_p90)}.`}
          />
        </div>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-semibold">Ablation: có RAG và không RAG</CardTitle>
            <CardDescription>AC@1 service + fault type trên {splitLabel(head.split)}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {abl ? (
              <>
                <AblationRow label={methodLabel(abl.full.method)} level={abl.full.service_fault} />
                <AblationRow label={methodLabel(abl.norag.method)} level={abl.norag.service_fault} />
                <p className="text-sm">
                  Chênh lệch:{" "}
                  <Num>
                    {abl.delta === null ? "—" : `${abl.delta >= 0 ? "+" : ""}${(abl.delta * 100).toFixed(1)} điểm %`}
                  </Num>
                </p>
                {!abl.sameCommit ? (
                  <Note>
                    Hai lần chạy khác commit ({abl.full.git} và {abl.norag.git}): chênh lệch gồm cả thay đổi code khác,
                    không chỉ do RAG. Ablation chuẩn chạy cùng commit trên Test (~10/12).
                  </Note>
                ) : null}
              </>
            ) : (
              <p className="text-sm text-muted-foreground">Chưa có lần chạy agent không RAG trên {splitLabel(head.split)}.</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-semibold">Theo loại lỗi</CardTitle>
            <CardDescription>
              Avg@5 mức service theo fault type, agent so với {baseline ? methodLabel(baseline.method) : "baseline"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {rows.length ? (
              <FaultChart rows={rows} baselineLabel={baseline ? methodLabel(baseline.method) : null} />
            ) : (
              <p className="text-sm text-muted-foreground">Chưa có số theo loại lỗi.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}

function AblationRow({ label, level }: { label: string; level: LevelScore | null }) {
  const v = level?.ac1 ?? 0;
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="font-medium">{label}</span>
        <span className="tabular-nums">
          <Num>{formatScore(level?.ac1)}</Num> <span className="text-xs text-muted-foreground">{formatCi(level?.ac1_ci95)}</span>
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
        <div className="h-full rounded-full bg-primary" style={{ width: `${v * 100}%` }} />
      </div>
    </div>
  );
}

// ---------------- 3. Ngoài benchmark ----------------
function Outside({ data }: { data: EvalSummary }) {
  const gen = generalization(data);
  return (
    <section aria-labelledby="eval-outside" data-tour="eval-outside" className="space-y-3">
      <SectionTitle>
        <span id="eval-outside">Ngoài benchmark</span>
      </SectionTitle>
      <div className="grid gap-4 xl:grid-cols-3">
        <TrackCard title="Live trên k3s (Track C)" icon={TimerIcon} section={data.live} />
        <TrackCard title="An toàn HITL (Track B)" icon={ShieldCheckIcon} section={data.safety} />
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-base font-semibold">Generalization Test</CardTitle>
              {gen ? <KindBadge kind={gen.run.split_kind} /> : null}
            </div>
            <CardDescription>RE2-TT + RE3-OB, chỉ báo cáo; mục tiêu ≥ 95% output hợp lệ</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {gen ? (
              <>
                <MetricLine
                  label="Output hợp lệ"
                  display={gen.run.agent ? `${gen.run.agent.valid_outputs}/${gen.run.agent.n} (${formatPct(gen.validRate)})` : "—"}
                  target={`≥ ${formatPct(TARGET.validOutput)}`}
                  ok={gen.validRate === null ? null : gen.validRate >= TARGET.validOutput}
                />
                {Object.entries(gen.run.by_dataset).map(([name, d]) => (
                  <MetricLine
                    key={name}
                    label={`AC@1 service ${name.toUpperCase()}`}
                    display={`${formatScore(d.service?.ac1)} ${formatCi(d.service?.ac1_ci95)}`}
                    target=""
                    ok={null}
                  />
                ))}
              </>
            ) : (
              <p className="text-muted-foreground">Chờ ~10/12: tập giữ kín, chỉ chạy một lần sau khi freeze agent.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}

function TrackCard({ title, icon: Icon, section }: { title: string; icon: typeof TimerIcon; section: TrackSection }) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <Icon className="size-4 text-muted-foreground" aria-hidden />
          <CardTitle className="text-base font-semibold">{title}</CardTitle>
          <KindBadge kind={section.split_kind} />
        </div>
        <CardDescription>
          Đợt {section.batch}, {formatDate(section.date)}. {section.note}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {section.metrics.map((m) => (
          <MetricLine key={m.key} label={m.label} display={m.display} target={m.target} ok={m.ok} />
        ))}
        <p className="pt-1 text-xs text-muted-foreground">Nguồn: {section.source}</p>
      </CardContent>
    </Card>
  );
}

function MetricLine({ label, display, target, ok }: { label: string; display: string; target: string; ok: boolean | null }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="min-w-0 text-muted-foreground">{label}</span>
      <span className="shrink-0 text-right">
        <Num>{display}</Num>
        {target ? <span className="ml-1.5 text-xs text-muted-foreground">({target})</span> : null}
        {ok === null ? null : (
          <span className={cn("ml-1.5 text-xs font-medium", ok ? "text-success" : "text-critical")}>{ok ? "đạt" : "chưa đạt"}</span>
        )}
      </span>
    </div>
  );
}

// ---------------- bảng đầy đủ ----------------
const HEAD =
  "[&_th:first-child]:pl-4 [&_th:last-child]:pr-4";
const NUM = "text-right font-mono tabular-nums";

function FullTable({ data }: { data: EvalSummary }) {
  const runs = tableRuns(data);
  return (
    <details data-tour="eval-table" className="group rounded-xl border bg-card">
      <summary className="cursor-pointer px-4 py-3 text-sm font-medium select-none md:px-6">
        Bảng đầy đủ ({runs.length} lần chạy, mọi split)
      </summary>
      <div className="overflow-x-auto border-t">
        <Table>
          <TableHeader className={HEAD}>
            <TableRow>
              <TableHead>Split</TableHead>
              <TableHead>Phương pháp</TableHead>
              <TableHead className="text-right">n</TableHead>
              <TableHead className="text-right">Lỗi</TableHead>
              <TableHead className="text-right">AC@1 service</TableHead>
              <TableHead className="text-right">AC@3 service</TableHead>
              <TableHead className="text-right">AC@1 service + fault</TableHead>
              <TableHead className="text-right">Avg@5</TableHead>
              <TableHead className="text-right">McNemar p vs baseline mạnh nhất (service · + fault)</TableHead>
              <TableHead>Commit · chạy lúc</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="[&_td:first-child]:pl-4 [&_td:last-child]:pr-4">
            {runs.map((r) => {
              const strongest = r.role === "agent" ? strongestBaseline(data, r.split) : null;
              const pSvc = strongest ? pairedTest(r, strongest.method, "service") : null;
              const pFault = strongest ? pairedTest(r, strongest.method, "service_fault") : null;
              return (
                <TableRow key={`${r.split}-${r.method}`}>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      {splitLabel(r.split)}
                      <KindBadge kind={r.split_kind} />
                    </div>
                  </TableCell>
                  <TableCell className={cn(r.role === "agent" && "font-medium")}>{methodLabel(r.method)}</TableCell>
                  <TableCell className={NUM}>{r.n}</TableCell>
                  <TableCell className={cn(NUM, r.errors && "text-critical")}>{r.errors}</TableCell>
                  <TableCell className={NUM}>
                    <ScoreCell level={r.service} />
                  </TableCell>
                  <TableCell className={NUM}>{formatScore(r.service?.ac3)}</TableCell>
                  <TableCell className={NUM}>
                    <ScoreCell level={r.service_fault} />
                  </TableCell>
                  <TableCell className={NUM}>{formatScore(r.service?.avg5)}</TableCell>
                  <TableCell className={NUM}>
                    {strongest && (pSvc || pFault)
                      ? `${formatP(pSvc?.p)} · ${formatP(pFault?.p)} (${methodLabel(strongest.method)})`
                      : "—"}
                  </TableCell>
                  <TableCell className="text-xs whitespace-nowrap text-muted-foreground">
                    <code className="font-mono">{r.git ?? "?"}</code> · {formatCreated(r.created)}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </details>
  );
}

function ScoreCell({ level }: { level: LevelScore | null }) {
  if (!level) return <>—</>;
  return (
    <>
      {formatScore(level.ac1)} <span className="text-xs text-muted-foreground">{formatCi(level.ac1_ci95)}</span>
    </>
  );
}
