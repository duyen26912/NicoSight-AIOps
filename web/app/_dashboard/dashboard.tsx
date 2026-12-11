"use client";

// Trang Tổng quan: lời chào theo tài khoản + kỳ đang xem, khu KPI (kpi-row.tsx: Tổng Incidents + 4 thẻ 2 × 2),
// "Cần Team Lead xử lý", xu hướng sự cố, chất lượng chẩn đoán AI, service bị ảnh hưởng + hoạt động.
// G6-10: Team Lead có thêm hàng "Post-mortem cần review" (mọi thời gian, không theo ô Khoảng thời gian).
// Unslop (26/11/2026): bỏ sparkline, số 0 đệm; điểm nhấn màu dồn vào biểu đồ.
// Bổ sung theo benchmark (26/11/2026): hạn duyệt từng đề xuất (SAP Fiori
// Worklist) · thứ tự khối theo vai trò: Team Lead thấy "Cần xử lý" trước, SRE thấy "Cần phân loại" + "Đề xuất cần
// gửi duyệt" trước (Fiori Overview Page) · chất lượng chẩn đoán AI (Langfuse)
// · service gây lỗi vs bị ảnh hưởng.
// Dữ liệu: GET /incidents (hook chung của màn danh sách, poll 3 s). Trang cuộn bình thường.
import { CalendarIcon, RefreshCwIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { useIncidents } from "@/app/incidents/use-incidents";
import { PageHeader } from "@/components/page-header";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import { accountName } from "@/lib/account-name";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { computeDashboard, RANGE_LABEL, RANGE_MS, RANGE_SHORT, rangePhrase, type RangeKey } from "./data";
import { IncidentTrendChart, TrendLegend } from "./incident-chart";
// Tạm ẩn khối đề xuất theo vai trò (G5-44): bỏ comment các dòng "TẠM ẨN" bên dưới để hiện lại.
// TẠM ẨN: import { AiQualityCard, SreWorkCard } from "./insights";
import { AiQualityCard } from "./insights";
import { computeKpis, computeTotalTrend, type TotalRange } from "./kpi";
import { KpiSection } from "./kpi-row";
import { computeAiQuality, reviewQueue } from "./metrics";
// TẠM ẨN: import { ActivityCard, ProposalApprovalsCard, TopServicesCard } from "./panels";
import { ActivityCard, PostMortemReviewCard, TopServicesCard } from "./panels";
// TẠM ẨN: import { useIncidentDetails } from "./use-incident-details";

const RANGES = Object.keys(RANGE_LABEL) as RangeKey[];
/** Tab của biểu đồ Xu hướng sự cố: CHỈ đổi kỳ của biểu đồ; ô Khoảng thời gian góc phải lọc toàn Dashboard. */
const CHART_TABS: RangeKey[] = ["24h", "7d", "30d"];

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
  const [range, setRangeState] = useState<RangeKey>("7d");
  // Kỳ riêng của biểu đồ: theo ô thời gian góc phải khi ô đó đổi, nhưng tab trên biểu đồ chỉ đổi biểu đồ.
  const [chartRange, setChartRange] = useState<RangeKey>("7d");
  // Kỳ riêng của thẻ Tổng Incidents (7 ngày / 30 ngày), theo ô góc phải khi ô đó chọn đúng một trong hai kỳ này.
  const setRange = (r: RangeKey) => {
    setRangeState(r);
    setChartRange(r);
  };
  const now = updatedAt?.getTime() ?? 0;
  const stats = useMemo(() => (data ? computeDashboard(data, range, now) : null), [data, range, now]);
  const chart = useMemo(
    () => (data ? (chartRange === range && stats ? stats.chart : computeDashboard(data, chartRange, now).chart) : []),
    [data, chartRange, range, stats, now],
  );
  // Thẻ Tổng Incidents theo bộ lọc ở header (24 giờ / 7 ngày / 30 ngày / Toàn bộ).
  const totalRange: TotalRange = range;
  const total = useMemo(() => (data ? computeTotalTrend(data, stats!.ref, totalRange) : null), [data, stats, totalRange]);
  const kpis = useMemo(() => (data ? computeKpis(data, stats!.ref, RANGE_MS[range]) : null), [data, stats, range]);
  // G7-04: thẻ Chất lượng AI đếm cùng tập incident với thẻ Tổng (cùng mốc bắt đầu kỳ theo ngày lịch).
  const ai = useMemo(() => (data && stats && total ? computeAiQuality(data, stats.ref, stats.ref - total.from) : null), [data, stats, total]);
  const rangeLabel = RANGE_LABEL[range];
  const loading = !data && !error;
  const showAllTime = range === "all" ? undefined : () => setRange("all");
  const { user } = useAuth();
  // G6-10: việc review post-mortem của Team Lead không phụ thuộc kỳ đang xem — còn chờ là còn hiện.
  const reviews = useMemo(() => (data && user?.role === "lead" ? reviewQueue(data).items : null), [data, user?.role]);
  // TẠM ẨN (G5-44): dữ liệu chỉ phục vụ khối đề xuất theo vai trò.
  // const isSre = user?.role === "sre";
  // // Chi tiết cho nhóm nhỏ: incident chờ duyệt (hạn duyệt) + với SRE, ứng viên có đề xuất nháp / hết hạn.
  // const detailTargets = useMemo(() => {
  //   if (!stats) return [];
  //   const seen = new Set<string>();
  //   return [...stats.pendingApprovals, ...(isSre ? stats.draftCandidates : [])].filter((i) => !seen.has(i.id) && !!seen.add(i.id));
  // }, [stats, isSre]);
  // const { details, ready: detailsReady } = useIncidentDetails(detailTargets);
  const phrase = rangePhrase(rangeLabel);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      {/* Từ xl cụm thao tác rộng đúng bằng một thẻ KPI nhỏ (1/4 hàng trừ 12px khe) để thẳng cột với "Incident đang mở". */}
      <PageHeader
        className="xl:[&>div:last-child]:w-[calc(25%-0.75rem)]"
        title={user ? `Xin chào, ${accountName(user)}!` : "Tổng quan"}
        description={
          <MetaLine>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !firstLoad} />
          </MetaLine>
        }
        actions={
          <>
            <Select value={range} onValueChange={(v) => v && setRange(v as RangeKey)} items={RANGE_LABEL}>
              <SelectTrigger className="w-44 bg-card data-[size=default]:h-9 xl:w-auto xl:min-w-0 xl:flex-1" aria-label="Khoảng thời gian">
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
              {/* Màn xl hẹp: cột thẻ không đủ chỗ cho cả chữ, chỉ còn icon. */}
              <span className="xl:max-[1440px]:sr-only">Làm mới</span>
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

      <KpiSection
        total={total}
        totalRange={totalRange}
        kpis={kpis}
        period={range === "all" ? null : RANGE_SHORT[range]}
        loading={loading}
      />

      {/* Bố cục GIỐNG NHAU cho SRE và Team Lead.
          Hàng 2: Chất lượng AI 35% + Xu hướng sự cố 65%. Hàng 3: 2 card bằng nhau. (Khối đề xuất theo role đang tạm ẩn.) */}
      {stats ? (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,35fr)_minmax(0,65fr)]">
            <AiQualityCard ai={ai ?? stats.ai} rangePhrase={phrase} />

            <Card className="gap-3">
              <CardHeader>
                <CardTitle className="text-base font-semibold">Xu hướng sự cố</CardTitle>
                <CardDescription>
                  Số incident mới và đã xử lý theo {chartRange === "24h" ? "giờ" : "ngày"}
                </CardDescription>
                <CardAction>
                  <Tabs value={CHART_TABS.includes(chartRange) ? chartRange : null} onValueChange={(v) => v && setChartRange(v as RangeKey)}>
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
                <IncidentTrendChart data={chart} className="h-48" />
              </CardContent>
            </Card>
          </div>

          {/* TẠM ẨN (G5-44). Khối đề xuất theo vai trò: riêng một hàng, cả bề ngang.
          {isSre ? (
            <SreWorkCard
              triage={stats.triage}
              candidates={stats.draftCandidates}
              details={details}
              ready={detailsReady}
              now={stats.ref}
            />
          ) : (
            <ProposalApprovalsCard items={stats.pendingApprovals} details={details} ready={detailsReady} />
          )}
          */}

          {reviews ? <PostMortemReviewCard items={reviews} now={stats.ref} /> : null}

          <div className="grid gap-4 xl:grid-cols-2">
            {/* Trống trong khoảng đang chọn → thao tác sửa: xem toàn bộ thời gian (spec F7). */}
            <TopServicesCard services={stats.topServices} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
            <ActivityCard items={stats.activity} now={stats.ref} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
          </div>
        </>
      ) : loading ? (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,35fr)_minmax(0,65fr)]">
            <LoadingCard rows={4} />
            <LoadingCard rows={4} />
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <LoadingCard rows={3} />
            <LoadingCard rows={3} />
          </div>
        </>
      ) : null}
    </main>
  );
}
