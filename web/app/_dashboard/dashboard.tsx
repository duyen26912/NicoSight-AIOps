"use client";

// Trang Tổng quan: tiêu đề + kỳ đang xem, 4 con số chính (nhãn · số · thay đổi so với kỳ trước), "Cần Team Lead xử lý",
// xu hướng sự cố (biểu đồ chính, 2/3 bề ngang) + phân bố trạng thái (biểu đồ tròn dải xanh), service bị ảnh hưởng + hoạt động.
// Unslop (26/11/2026): bỏ lời chào, ô icon màu và sparkline ở KPI, số 0 đệm; điểm nhấn màu dồn vào biểu đồ.
// Dữ liệu: GET /incidents (hook chung của màn danh sách, poll 3 s). Trang cuộn bình thường.
import { CalendarIcon, RefreshCwIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { useIncidents } from "@/app/incidents/use-incidents";
import { PageHeader } from "@/components/page-header";
import { StatCard, type Trend } from "@/components/stat-card";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem, MetaLine, UpdateStatus } from "@/components/update-status";
import { cn } from "@/lib/utils";

import { computeDashboard, RANGE_LABEL, RANGE_SHORT, rangePhrase, type RangeKey } from "./data";
import { IncidentTrendChart, StatusBreakdown, TrendLegend } from "./incident-chart";
import { ActivityCard, PendingApprovalsCard, TopServicesCard } from "./panels";

const RANGES = Object.keys(RANGE_LABEL) as RangeKey[];
/** Tab nhanh trên biểu đồ (template: 24h · 7 ngày · 30 ngày); "Toàn bộ" chọn ở ô Khoảng thời gian. */
const CHART_TABS: RangeKey[] = ["24h", "7d", "30d"];

/** So sánh với kỳ trước. `upIsGood`: tăng là tốt (đã xử lý) hay xấu (incident mới). */
function trendOf(cur: number, prev: number | null, upIsGood: boolean): Trend | undefined {
  if (prev === null) return undefined;
  const diff = cur - prev;
  return {
    value: `${diff > 0 ? "+" : diff < 0 ? "−" : "±"}${Math.abs(diff)}`,
    direction: diff > 0 ? "up" : diff < 0 ? "down" : "flat",
    good: diff === 0 ? undefined : (diff > 0) === upIsGood,
  };
}

function LoadingCard({ className, rows = 3 }: { className?: string; rows?: number }) {
  return (
    <Card className={className}>
      <CardHeader>
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-4 w-64" />
      </CardHeader>
      <CardContent className="space-y-3">
        {Array.from({ length: rows }, (_, i) => (
          <Skeleton key={i} className="h-9 w-full" />
        ))}
      </CardContent>
    </Card>
  );
}

export function Dashboard() {
  // Dùng chung hook của màn danh sách (MVP-11): cùng nguồn, cùng chu kỳ poll, mock phản ánh thao tác ở màn chi tiết.
  const { data, error, loading: firstLoad, fetching, updatedAt, pollMs, refresh } = useIncidents();
  const [range, setRange] = useState<RangeKey>("7d");
  const now = updatedAt?.getTime() ?? 0;
  const stats = useMemo(() => (data ? computeDashboard(data, range, now) : null), [data, range, now]);
  const rangeLabel = RANGE_LABEL[range];
  const vsPrev = `so với ${range === "all" ? "kỳ trước" : RANGE_SHORT[range]} trước`;
  const loading = !data && !error;
  const showAllTime = range === "all" ? undefined : () => setRange("all");

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Tổng quan"
        description={
          <MetaLine>
            <MetaItem icon={CalendarIcon}>{rangeLabel}</MetaItem>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !firstLoad} />
          </MetaLine>
        }
        actions={
          <>
            <Select value={range} onValueChange={(v) => v && setRange(v as RangeKey)} items={RANGE_LABEL}>
              <SelectTrigger className="w-44 bg-card data-[size=default]:h-9" aria-label="Khoảng thời gian">
                <CalendarIcon className="text-muted-foreground" />
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {RANGES.map((r) => (
                  <SelectItem key={r} value={r}>
                    {RANGE_LABEL[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={firstLoad}>
              <RefreshCwIcon className={cn(firstLoad && "animate-spin")} aria-hidden />
              Làm mới
            </Button>
          </>
        }
      />

      {error ? (
        <ErrorBanner
          error={error}
          what="dữ liệu tổng quan"
          staleSince={updatedAt}
          hasData={data !== null}
          onRetry={refresh}
          retrying={fetching}
        />
      ) : null}

      {/* Con số chính: nhãn · số · thay đổi kèm mốc so sánh. Không icon / sparkline (màu dồn vào biểu đồ). */}
      <section aria-label="Chỉ số chính" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          layout="figure"
          label="Incident đang mở"
          loading={loading}
          value={stats ? stats.openCount : "—"}
          trend={stats ? trendOf(stats.newCount, stats.prevNewCount, false) : undefined}
          footnote={stats ? (stats.prevNewCount === null ? `${stats.newCount} incident mới` : `mới ${vsPrev}`) : undefined}
        />
        <StatCard
          layout="figure"
          label="Incident nghiêm trọng"
          loading={loading}
          value={stats ? stats.openCritical : "—"}
          valueClassName={cn(stats?.openCritical && "text-critical")}
          footnote="Mức Critical, đang mở"
        />
        <StatCard
          layout="figure"
          label="Chờ phê duyệt"
          loading={loading}
          value={stats ? stats.awaiting : "—"}
          footnote="Chờ Team Lead duyệt"
        />
        <StatCard
          layout="figure"
          label={`Đã xử lý (${RANGE_SHORT[range]})`}
          loading={loading}
          value={stats ? stats.resolvedCount : "—"}
          trend={stats ? trendOf(stats.resolvedCount, stats.prevResolvedCount, true) : undefined}
          footnote={stats ? (stats.prevResolvedCount === null ? rangeLabel : vsPrev) : undefined}
        />
      </section>

      {stats ? (
        <>
          <PendingApprovalsCard items={stats.pendingApprovals} now={stats.ref} />

          {/* Biểu đồ xu hướng là biểu đồ chính (2/3); phân bố trạng thái là biểu đồ tròn + danh sách, hẹp hơn. */}
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card className="gap-3">
              <CardHeader>
                <CardTitle className="text-base font-medium">Xu hướng sự cố</CardTitle>
                <CardDescription>
                  Số incident mới và đã xử lý theo {range === "24h" ? "giờ" : "ngày"} {rangePhrase(rangeLabel)}
                </CardDescription>
                <CardAction>
                  <Tabs value={CHART_TABS.includes(range) ? range : null} onValueChange={(v) => v && setRange(v as RangeKey)}>
                    <TabsList className="h-9">
                      {CHART_TABS.map((r) => (
                        <TabsTrigger key={r} value={r} className="px-3">
                          {RANGE_SHORT[r]}
                        </TabsTrigger>
                      ))}
                    </TabsList>
                  </Tabs>
                </CardAction>
              </CardHeader>
              <CardContent className="space-y-2">
                <TrendLegend />
                <IncidentTrendChart data={stats.chart} />
              </CardContent>
            </Card>

            <Card className="gap-3">
              <CardHeader>
                <CardTitle className="text-base font-medium">Phân bố trạng thái</CardTitle>
                <CardDescription>
                  {stats.inRangeTotal} incident {rangePhrase(rangeLabel)}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <StatusBreakdown stages={stats.pipeline} total={stats.inRangeTotal} />
              </CardContent>
            </Card>
          </div>

          {/* Hai khối phân trang 5 dòng nên cao tương đương: giãn bằng nhau để chân trang (phân trang) thẳng hàng. */}
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            {/* Trống trong khoảng đang chọn → thao tác sửa: xem toàn bộ thời gian (spec F7). */}
            <TopServicesCard services={stats.topServices} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
            <ActivityCard items={stats.activity} now={stats.ref} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
          </div>
        </>
      ) : loading ? (
        <>
          <LoadingCard rows={2} />
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <LoadingCard rows={4} />
            <LoadingCard rows={4} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            <LoadingCard rows={3} />
            <LoadingCard rows={3} />
          </div>
        </>
      ) : null}
    </main>
  );
}
