"use client";

// Trang Tổng quan (template Dashboard NicoSight): lời chào + bộ lọc khoảng thời gian, 4 KPI có sparkline,
// "Cần Team Lead xử lý", xu hướng sự cố + phân bố trạng thái, service bị ảnh hưởng + hoạt động gần đây.
// Dữ liệu: GET /incidents (hook chung của màn danh sách, poll 3 s). Trang cuộn bình thường.
import { AlertTriangleIcon, BellIcon, CalendarIcon, CircleCheckIcon, RefreshCwIcon, ShieldCheckIcon, TriangleAlertIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { LIST_POLL_MS, useIncidents } from "@/app/incidents/use-incidents";
import { formatClock } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { StatCard, type Trend } from "@/components/stat-card";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { computeDashboard, RANGE_LABEL, RANGE_SHORT, type RangeKey } from "./data";
import { IncidentTrendChart, STAGE_COLOR, StatusDonut, TrendLegend } from "./incident-chart";
import { ActivityCard, PendingApprovalsCard, TopServicesCard } from "./panels";

const RANGES = Object.keys(RANGE_LABEL) as RangeKey[];
/** Tab nhanh trên biểu đồ (template: 24h · 7 ngày · 30 ngày); "Toàn bộ" chọn ở ô Khoảng thời gian. */
const CHART_TABS: RangeKey[] = ["24h", "7d", "30d"];

const pad2 = (n: number) => n.toString().padStart(2, "0");

function greeting(hour: number | undefined): string {
  if (hour === undefined) return "Xin chào"; // lúc SSR chưa biết giờ máy người dùng
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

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
  const { user } = useAuth();
  // Dùng chung hook của màn danh sách (MVP-11): cùng nguồn, cùng chu kỳ poll, mock phản ánh thao tác ở màn chi tiết.
  const { data, error, loading: fetching, updatedAt, refresh } = useIncidents();
  const [range, setRange] = useState<RangeKey>("7d");
  const now = updatedAt?.getTime() ?? 0;
  const stats = useMemo(() => (data ? computeDashboard(data, range, now) : null), [data, range, now]);
  const rangeLabel = RANGE_LABEL[range];
  const vsPrev = `so với ${range === "all" ? "kỳ trước" : RANGE_SHORT[range]} trước`;
  const loading = !data && !error;
  const name = user?.display_name || user?.username;

  return (
    <main className="flex-1 space-y-5 p-4 md:p-6">
      <PageHeader
        title={
          <>
            {greeting(updatedAt?.getHours())}
            {name ? `, ${name}` : ""}{" "}
            <span aria-hidden>👋</span>
          </>
        }
        description={
          <>
            Tổng quan hệ thống và xử lý sự cố AI
            {updatedAt ? ` · Cập nhật lần cuối: ${formatClock(updatedAt)}` : null}
          </>
        }
        actions={
          <>
            <Select value={range} onValueChange={(v) => v && setRange(v as RangeKey)} items={RANGE_LABEL}>
              <SelectTrigger className="h-9 min-w-40 bg-card" aria-label="Khoảng thời gian">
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
            <Button variant="outline" size="icon-lg" className="bg-card" onClick={refresh} disabled={fetching} aria-label="Làm mới">
              <RefreshCwIcon className={cn(fetching && "animate-spin")} aria-hidden />
            </Button>
            <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
              <span className={cn("size-2 rounded-full", USE_MOCKS ? "bg-muted-foreground/50" : "animate-pulse bg-success")} aria-hidden />
              {USE_MOCKS ? "Dữ liệu mẫu (mock)" : `Tự động cập nhật (${LIST_POLL_MS / 1000}s)`}
            </span>
          </>
        }
      />

      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-2.5 text-sm text-destructive"
        >
          <AlertTriangleIcon className="size-4 shrink-0" aria-hidden />
          <span className="flex-1">
            Không tải được danh sách incident ({error.message}).{data ? " Đang hiển thị dữ liệu lần tải trước." : ""}
          </span>
          <Button variant="outline" size="sm" onClick={refresh}>
            Thử lại
          </Button>
        </div>
      ) : null}

      <section aria-label="Chỉ số chính" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          layout="leading"
          label="Active Incidents"
          icon={BellIcon}
          tone="primary"
          loading={loading}
          value={stats ? pad2(stats.openCount) : "—"}
          valueClassName="text-4xl"
          sparkline={stats?.chart.map((c) => c.opened)}
          trend={stats ? trendOf(stats.newCount, stats.prevNewCount, false) : undefined}
          footnote={stats ? (stats.prevNewCount === null ? `${stats.newCount} incident mới` : `mới ${vsPrev}`) : undefined}
        />
        <StatCard
          layout="leading"
          label="Critical Incidents"
          icon={TriangleAlertIcon}
          tone="critical"
          loading={loading}
          value={stats ? pad2(stats.openCritical) : "—"}
          valueClassName={cn("text-4xl", stats?.openCritical && "text-critical")}
          sparkline={stats?.chart.map((c) => c.critical)}
          footnote="Cần ưu tiên xử lý"
        />
        <StatCard
          layout="leading"
          label="Pending Approvals"
          icon={ShieldCheckIcon}
          tone="warning"
          loading={loading}
          value={stats ? pad2(stats.awaiting) : "—"}
          valueClassName="text-4xl"
          sparkline={stats?.chart.map((c) => c.awaiting)}
          footnote="Chờ Team Lead duyệt"
        />
        <StatCard
          layout="leading"
          label={`Resolved (${RANGE_SHORT[range]})`}
          icon={CircleCheckIcon}
          tone="success"
          loading={loading}
          value={stats ? pad2(stats.resolvedCount) : "—"}
          valueClassName="text-4xl"
          sparkline={stats?.chart.map((c) => c.resolved)}
          trend={stats ? trendOf(stats.resolvedCount, stats.prevResolvedCount, true) : undefined}
          footnote={stats ? (stats.prevResolvedCount === null ? rangeLabel : vsPrev) : undefined}
        />
      </section>

      {stats ? (
        <>
          <PendingApprovalsCard items={stats.pendingApprovals} now={stats.ref} />

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <Card className="gap-3">
              <CardHeader>
                <CardTitle className="text-base font-semibold">Xu hướng sự cố (Incident Trends)</CardTitle>
                <CardDescription>
                  Số incident mới và đã xử lý theo {range === "24h" ? "giờ" : "ngày"} · {rangeLabel.toLowerCase()}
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

            {/* @container: donut cạnh chú thích khi card đủ rộng (≥ 26rem), hẹp hơn thì xếp chồng — không cắt nhãn. */}
            <Card className="@container gap-3">
              <CardHeader>
                <CardTitle className="text-base font-semibold">Phân bố trạng thái Incident</CardTitle>
                <CardDescription>
                  Tổng {stats.inRangeTotal} incident trong {rangeLabel.toLowerCase()}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-1 flex-col items-center gap-5 @[26rem]:flex-row">
                <StatusDonut stages={stats.pipeline} total={stats.inRangeTotal} />
                <ul className="w-full min-w-0 flex-1 space-y-2.5 text-sm">
                  {stats.pipeline.map((s) => (
                    <li key={s.key} className="flex items-center gap-2.5">
                      <span className="size-2.5 shrink-0 rounded-full" style={{ background: STAGE_COLOR[s.key] }} aria-hidden />
                      <span className="min-w-0 flex-1 truncate whitespace-nowrap text-muted-foreground" title={s.label}>
                        {s.label}
                      </span>
                      <span className="font-semibold tabular-nums">{s.count}</span>
                      <span className="w-11 shrink-0 text-right text-muted-foreground tabular-nums">
                        ({stats.inRangeTotal ? Math.round((s.count / stats.inRangeTotal) * 100) : 0}%)
                      </span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>

          {/* items-start: mỗi khối cao theo đủ nội dung của nó (danh sách dài không kéo giãn khối bên cạnh). */}
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            <TopServicesCard services={stats.topServices} rangeLabel={rangeLabel} />
            <ActivityCard items={stats.activity} now={stats.ref} rangeLabel={rangeLabel} />
          </div>
        </>
      ) : loading ? (
        <>
          <LoadingCard rows={2} />
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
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
