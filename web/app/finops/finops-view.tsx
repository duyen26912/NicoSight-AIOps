"use client";

// Trang FinOps (G5-10, PRD E.9): chi tiêu LLM theo ngày so với ngân sách, theo thành phần / loại / model,
// top incident, chat theo người hỏi, p50 / p90. Chỉ đọc: GET /finops/summary. Khoảng thời gian giữ trên URL.
import {
  CalendarIcon,
  CircleDollarSignIcon,
  CoinsIcon,
  CompassIcon,
  HashIcon,
  ReceiptTextIcon,
  RefreshCwIcon,
  TimerIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { PageHeader } from "@/components/page-header";
import { usePageTour, useProductTour } from "@/components/product-tour";
import { StatCard } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { FinOpsSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

import { DailyCostChart } from "./daily-chart";
import {
  componentLabel,
  dailyBudgetView,
  dayPoints,
  DEFAULT_DAYS,
  formatCount,
  formatMs,
  formatPercent,
  formatUsd,
  kindLabel,
  parseDays,
  RANGE_DAYS,
  RANGE_LABEL,
  totalTokens,
  type DailyBudgetView,
  type RangeDays,
} from "./display";
import { BreakdownCard, ChatByUserCard, DistributionCard, TopIncidentsCard } from "./panels";
import { useFinOps } from "./use-finops";

export function FinOpsView() {
  const router = useRouter();
  const pathname = usePathname();
  const { start: startTour } = useProductTour();
  const days = parseDays(useSearchParams().get("days"));
  const setDays = (d: RangeDays) => router.replace(d === DEFAULT_DAYS ? pathname : `${pathname}?days=${d}`, { scroll: false });
  const { data, error, loading, fetching, updatedAt, pollMs, refresh } = useFinOps(days);
  const rangeLabel = RANGE_LABEL[`${days}`];
  usePageTour("finops", Boolean(data));

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Chi phí LLM"
        description={
          <MetaLine>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
          </MetaLine>
        }
        actions={
          <>
            <div data-tour="finops-range">
              <Select value={`${days}`} onValueChange={(v) => v && setDays(parseDays(v))} items={RANGE_LABEL}>
                <SelectTrigger className="w-44 bg-card data-[size=default]:h-9" aria-label="Khoảng thời gian">
                  <CalendarIcon className="text-muted-foreground" />
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {RANGE_DAYS.map((d) => (
                    <SelectItem key={d} value={`${d}`}>
                      {RANGE_LABEL[`${d}`]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={loading}>
              <RefreshCwIcon className={cn(loading && "animate-spin")} aria-hidden />
              Làm mới
            </Button>
            <Button
              variant="outline"
              size="icon-lg"
              className="bg-card"
              onClick={() => startTour("finops")}
              aria-label="Xem hướng dẫn trang này"
              title="Xem hướng dẫn trang này"
            >
              <CompassIcon aria-hidden />
            </Button>
          </>
        }
      />

      {error ? (
        <ErrorBanner
          error={error}
          what="chi phí LLM"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}

      {loading ? <Loading /> : null}
      {data ? <Content data={data} rangeLabel={rangeLabel} onWiden={days < 30 ? () => setDays(30) : undefined} /> : null}
    </main>
  );
}

function Loading() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Đang tải chi phí LLM">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-30 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-96 rounded-xl" />
      <Skeleton className="h-60 rounded-xl" />
    </div>
  );
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <div role="status" className="flex items-start gap-2 rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-sm">
      <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <span>{children}</span>
    </div>
  );
}

function budgetDescription(view: DailyBudgetView | null): string {
  if (!view) return "Chưa đặt ngân sách ngày (LLM_DAILY_BUDGET_USD)";
  const base = `Ngân sách ${formatUsd(view.budget)} mỗi ngày, chỉ để so sánh, không chặn RCA`;
  if (view.overDays > 0) return `${base}. Vượt ngân sách ${view.overDays} ngày`;
  if (view.maxDay > 0) return `${base}. Ngày cao nhất dùng ${formatPercent(view.maxDay / view.budget)}`;
  return base;
}

function Content({ data, rangeLabel, onWiden }: { data: FinOpsSummary; rangeLabel: string; onWiden?: () => void }) {
  const { totals, budget, llm_latency_ms: latency } = data;
  const view = dailyBudgetView(data);
  return (
    <>
      {data.storage === "memory" ? (
        <Notice>Backend chưa dùng Postgres: số chỉ tính từ lần khởi động gần nhất và mất khi restart.</Notice>
      ) : null}
      {data.unrecorded_events > 0 ? (
        <Notice>
          {formatCount(data.unrecorded_events)} lượt gọi không ghi được vào sổ chi phí, số trên trang có thể thấp hơn thực tế.
        </Notice>
      ) : null}

      <section aria-label="Tóm tắt chi phí" data-tour="finops-kpi" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Tổng chi"
          icon={CircleDollarSignIcon}
          tone="info"
          value={formatUsd(totals.cost_usd)}
          footnote={`${formatCount(totals.calls)} lượt gọi, ${formatCount(totals.failed_calls)} lỗi`}
        />
        <StatCard
          label="Chi hôm nay"
          icon={budget.over_budget ? TriangleAlertIcon : CoinsIcon}
          tone={budget.over_budget ? "critical" : "success"}
          value={formatUsd(budget.today_cost_usd)}
          valueClassName={cn(budget.over_budget && "text-critical")}
          footnote={
            budget.today_ratio === null
              ? "Chưa đặt ngân sách ngày"
              : `${budget.over_budget ? "Vượt: " : ""}${formatPercent(budget.today_ratio)} của ${formatUsd(budget.daily_budget_usd)}`
          }
        />
        <StatCard
          label="Tổng token"
          icon={HashIcon}
          tone="neutral"
          value={formatCount(totalTokens(totals))}
          footnote={`Vào ${formatCount(totals.input_tokens)}, ra ${formatCount(totals.output_tokens)}`}
        />
        <StatCard
          label="Độ trễ LLM p50"
          icon={TimerIcon}
          tone="warning"
          value={latency.count ? formatMs(latency.p50) : "—"}
          footnote={latency.count ? `p90 ${formatMs(latency.p90)}` : "Chưa có lượt gọi thành công"}
        />
      </section>

      {totals.calls === 0 ? (
        <Card>
          <EmptyState
            icon={ReceiptTextIcon}
            action={
              onWiden ? (
                <Button variant="outline" size="sm" onClick={onWiden}>
                  Xem 30 ngày qua
                </Button>
              ) : undefined
            }
          >
            Chưa có lượt gọi model nào trong khoảng {rangeLabel.toLowerCase()}.
          </EmptyState>
        </Card>
      ) : (
        <>
          <Card data-tour="finops-daily">
            <CardHeader>
              <CardTitle className="text-base font-semibold">Chi tiêu theo ngày</CardTitle>
              <CardDescription>{budgetDescription(view)}</CardDescription>
            </CardHeader>
            <CardContent>
              <DailyCostChart data={dayPoints(data.by_day)} budget={view} />
            </CardContent>
          </Card>

          <div data-tour="finops-breakdown" className="grid gap-4 lg:grid-cols-3">
            <BreakdownCard title="Theo thành phần" groups={data.by_component} total={totals.cost_usd} labelOf={componentLabel} />
            <BreakdownCard title="Theo loại" groups={data.by_kind} total={totals.cost_usd} labelOf={kindLabel} />
            <BreakdownCard title="Theo model" groups={data.by_model} total={totals.cost_usd} labelOf={(k) => k} />
          </div>

          <DistributionCard data={data} />

          <div data-tour="finops-tables" className="grid gap-4 2xl:grid-cols-2">
            <TopIncidentsCard items={data.top_incidents} />
            <ChatByUserCard items={data.chat_by_user} />
          </div>
        </>
      )}
    </>
  );
}
