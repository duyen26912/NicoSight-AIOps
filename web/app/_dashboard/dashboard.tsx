"use client";

// Trang Tổng quan (template Dashboard): lời chào + bộ lọc khoảng thời gian, 4 KPI, biểu đồ theo thời gian,
// tiến trình xử lý, service bị ảnh hưởng, việc cần xử lý, hoạt động gần đây. Dữ liệu: GET /incidents (poll 3 s).
//
// Bố cục một màn hình (desktop ≥ lg): chiều cao = 100dvh − top bar, trang không cuộn.
//   [Tiêu đề + bộ lọc]  [4 KPI]
//   lưới 12 cột × 2 hàng (minmax(0, …fr)):  Biểu đồ (8) | Tiến trình (4)
//                                           Service (4) | Cần xử lý (4) | Hoạt động (4)
// Mỗi khối giãn theo ô lưới; danh sách dài cuộn bên trong (ScrollArea). Màn nhỏ: xếp dọc, cuộn trang.
import { AlertTriangleIcon, BellRingIcon, CalendarIcon, CircleCheckIcon, RefreshCwIcon, ShieldCheckIcon, SirenIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { LIST_POLL_MS, useIncidents } from "@/app/incidents/use-incidents";
import { formatClock } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { StatCard, type Trend } from "@/components/stat-card";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { computeDashboard, RANGE_LABEL, type RangeKey } from "./data";
import { ChartLegendInline, IncidentChart } from "./incident-chart";
import { ActionItemsCard, ActivityCard, PipelineCard, TopServicesCard } from "./panels";

const RANGES = Object.keys(RANGE_LABEL) as RangeKey[];

/** Vị trí từng khối trong lưới desktop (dùng chung cho khối thật và khung loading). */
const AREA = {
  chart: "md:col-span-2 lg:col-span-8",
  pipeline: "md:col-span-2 lg:col-span-4",
  services: "lg:col-span-4",
  actions: "lg:col-span-4",
  activity: "md:col-span-2 lg:col-span-4",
} as const;

function greeting(hour: number | undefined): string {
  if (hour === undefined) return "Xin chào"; // lúc SSR chưa biết giờ máy người dùng
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

function trendOf(cur: number, prev: number | null): Trend | undefined {
  if (prev === null) return undefined;
  const diff = cur - prev;
  // Ít incident hơn kỳ trước là tốt.
  return { value: `${diff > 0 ? "+" : diff < 0 ? "−" : ""}${Math.abs(diff)}`, direction: diff > 0 ? "up" : diff < 0 ? "down" : "flat", good: diff < 0 };
}

function LoadingCard({ className }: { className?: string }) {
  return (
    <Card className={cn("lg:h-full lg:min-h-0", className)}>
      <CardHeader>
        <Skeleton className="h-5 w-40" />
        <Skeleton className="h-4 w-56" />
      </CardHeader>
      <CardContent className="space-y-3">
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-8 w-full" />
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
  const loading = !data && !error;
  const name = user?.display_name || user?.username;

  return (
    // lg:flex-none: flex-1 (basis 0) sẽ bỏ qua height trong cột flex không cố định chiều cao.
    <main className="flex flex-1 flex-col gap-4 p-4 md:p-6 lg:h-[calc(100dvh-var(--app-header-height))] lg:flex-none lg:px-6 lg:py-4">
      <PageHeader
        className="shrink-0"
        title={`${greeting(updatedAt?.getHours())}${name ? `, ${name}` : ""}`}
        description={
          <>
            Tình hình sự cố của hệ thống hôm nay ·{" "}
            {USE_MOCKS ? "dữ liệu mẫu (mock)" : `tự làm mới mỗi ${LIST_POLL_MS / 1000} giây`}
            {updatedAt ? ` · cập nhật lúc ${formatClock(updatedAt)}` : null}
          </>
        }
        actions={
          <>
            <Select value={range} onValueChange={(v) => v && setRange(v as RangeKey)} items={RANGE_LABEL}>
              <SelectTrigger className="h-9 min-w-44 bg-card" aria-label="Khoảng thời gian">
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
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={fetching}>
              <RefreshCwIcon className={cn(fetching && "animate-spin")} aria-hidden />
              Làm mới
            </Button>
          </>
        }
      />

      {error ? (
        <div
          role="alert"
          className="flex shrink-0 flex-wrap items-center gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-2 text-sm text-destructive"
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

      <section aria-label="Chỉ số chính" className="grid shrink-0 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          layout="leading"
          label="Incident mới"
          icon={SirenIcon}
          tone="primary"
          loading={loading}
          value={stats?.newCount ?? "—"}
          trend={stats ? trendOf(stats.newCount, stats.prevNewCount) : undefined}
          footnote={stats?.prevNewCount === null ? rangeLabel : "so với kỳ trước"}
        />
        <StatCard
          layout="leading"
          label="Đang mở"
          icon={BellRingIcon}
          tone="critical"
          loading={loading}
          value={stats?.open.length ?? "—"}
          footnote={stats ? `${stats.openCritical} critical · ${stats.affectedServices.length} service bị ảnh hưởng` : undefined}
        />
        <StatCard
          layout="leading"
          label="Chờ duyệt"
          icon={ShieldCheckIcon}
          tone="warning"
          loading={loading}
          value={stats?.awaiting ?? "—"}
          footnote="Chờ Team Lead duyệt đề xuất"
        />
        <StatCard
          layout="leading"
          label="Đã xử lý"
          icon={CircleCheckIcon}
          tone="success"
          loading={loading}
          value={stats?.resolvedCount ?? "—"}
          footnote={
            stats ? (stats.mttrMinutes !== null ? `MTTR trung bình ${stats.mttrMinutes} phút` : "Chưa có incident xử lý xong") : undefined
          }
        />
      </section>

      {stats || loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:min-h-0 lg:flex-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1.25fr)_minmax(0,1fr)]">
          {stats ? (
            <>
              <Card className={cn("gap-3 lg:h-full lg:min-h-0", AREA.chart)}>
                <CardHeader className="shrink-0">
                  <CardTitle className="text-base font-semibold">Incident theo thời gian</CardTitle>
                  <CardDescription>
                    <span className="font-semibold text-foreground tabular-nums">{stats.newCount}</span> incident mới · theo{" "}
                    {range === "24h" ? "giờ" : "ngày"} · {rangeLabel.toLowerCase()}
                  </CardDescription>
                  <CardAction className="hidden self-center sm:block">
                    <ChartLegendInline />
                  </CardAction>
                </CardHeader>
                <CardContent className="lg:min-h-0 lg:flex-1">
                  <IncidentChart data={stats.chart} className="lg:h-full lg:min-h-32" />
                </CardContent>
              </Card>
              <PipelineCard className={AREA.pipeline} stages={stats.pipeline} total={stats.inRangeTotal} rangeLabel={rangeLabel} />
              <TopServicesCard className={AREA.services} services={stats.topServices} rangeLabel={rangeLabel} />
              <ActionItemsCard className={AREA.actions} items={stats.actionItems} now={stats.ref} />
              <ActivityCard className={AREA.activity} items={stats.activity} now={stats.ref} />
            </>
          ) : (
            (Object.keys(AREA) as (keyof typeof AREA)[]).map((k) => <LoadingCard key={k} className={AREA[k]} />)
          )}
        </div>
      ) : null}
    </main>
  );
}
