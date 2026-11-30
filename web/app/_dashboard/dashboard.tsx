"use client";

// Trang Tổng quan: lời chào theo tài khoản + kỳ đang xem, 4 con số chính (nhãn · số · thay đổi so với kỳ trước), "Cần Team Lead xử lý",
// xu hướng sự cố (biểu đồ chính, 2/3 bề ngang) + phân bố trạng thái (biểu đồ tròn dải xanh), service bị ảnh hưởng + hoạt động.
// Unslop (26/11/2026): bỏ ô icon màu và sparkline ở KPI, số 0 đệm; điểm nhấn màu dồn vào biểu đồ.
// KPI cùng kiểu thẻ với trang Incidents (ô icon 40px nền nhạt góc phải); icon / màu = badge trạng thái tương ứng.
// Bổ sung theo benchmark (26/11/2026): bấm KPI mở danh sách đã lọc (Grafana) · hạn duyệt từng đề xuất (SAP Fiori
// Worklist) · thứ tự khối theo vai trò: Team Lead thấy "Cần xử lý" trước, SRE thấy "Cần phân loại" + "Đề xuất cần
// gửi duyệt" trước (Fiori Overview Page) · chất lượng chẩn đoán AI (Langfuse)
// · service gây lỗi vs bị ảnh hưởng.
// Dữ liệu: GET /incidents (hook chung của màn danh sách, poll 3 s). Trang cuộn bình thường.
import { ActivityIcon, CalendarIcon, RefreshCwIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { useIncidents } from "@/app/incidents/use-incidents";
import { SEVERITY_ICON, STATUS_ICON } from "@/components/incident-badges";
import { PageHeader } from "@/components/page-header";
import type { Trend } from "@/components/stat-card";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem, MetaLine, UpdateStatus } from "@/components/update-status";
import { accountName } from "@/lib/account-name";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { computeDashboard, RANGE_LABEL, RANGE_SHORT, rangePhrase, type RangeKey } from "./data";
import { IncidentTrendChart, StatusBreakdown, TrendLegend } from "./incident-chart";
import { AiQualityCard, SreWorkCard, TimingCard } from "./insights";
import { KpiRow } from "./kpi-row";
import { ActivityCard, ProposalApprovalsCard, TopServicesCard } from "./panels";
import { useIncidentDetails } from "./use-incident-details";

const RANGES = Object.keys(RANGE_LABEL) as RangeKey[];
/** Tab của biểu đồ Xu hướng sự cố: CHỈ đổi kỳ của biểu đồ; ô Khoảng thời gian góc phải lọc toàn Dashboard. */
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
  const [range, setRangeState] = useState<RangeKey>("7d");
  // Kỳ riêng của biểu đồ: theo ô thời gian góc phải khi ô đó đổi, nhưng tab trên biểu đồ chỉ đổi biểu đồ.
  const [chartRange, setChartRange] = useState<RangeKey>("7d");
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
  const rangeLabel = RANGE_LABEL[range];
  const vsPrev = `so với ${range === "all" ? "kỳ trước" : RANGE_SHORT[range]} trước`;
  const loading = !data && !error;
  const showAllTime = range === "all" ? undefined : () => setRange("all");
  const { user } = useAuth();
  const isSre = user?.role === "sre";
  // Chi tiết cho nhóm nhỏ: incident chờ duyệt (hạn duyệt) + với SRE, ứng viên có đề xuất nháp / hết hạn.
  const detailTargets = useMemo(() => {
    if (!stats) return [];
    const seen = new Set<string>();
    return [...stats.pendingApprovals, ...(isSre ? stats.draftCandidates : [])].filter((i) => !seen.has(i.id) && !!seen.add(i.id));
  }, [stats, isSre]);
  const { details, ready: detailsReady } = useIncidentDetails(detailTargets);
  const phrase = rangePhrase(rangeLabel);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title={user ? `Xin chào, ${accountName(user)}!` : "Tổng quan"}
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

      {/* Con số chính: cùng kiểu thẻ với trang Incidents (nhãn, số, ô icon góc phải) + thay đổi kèm mốc so sánh. */}
      {/* Thẻ đang chọn nền xanh (mặc định thẻ đầu); bấm thẻ khác thì nền xanh trượt sang, bấm lại thì mở danh sách. */}
      <KpiRow
        items={[
          {
            label: "Incident đang mở",
            href: "/incidents",
            icon: ActivityIcon,
            tone: "info",
            loading: loading,
            value: stats ? stats.openCount : "—",
            // Thẻ này tô màu theo chiều: tăng xanh lá, giảm đỏ (thẻ đang chọn nền xanh: chữ trắng như các thẻ khác).
            trend: stats ? trendOf(stats.newCount, stats.prevNewCount, true) : undefined,
            footnote: stats ? (stats.prevNewCount === null ? `${stats.newCount} incident mới` : vsPrev) : undefined,
          },
          {
            label: "Incident nghiêm trọng",
            href: "/incidents?severity=critical",
            icon: SEVERITY_ICON.critical, // = badge Critical
            tone: "critical",
            loading: loading,
            value: stats ? stats.openCritical : "—",
            valueClassName: cn(stats?.openCritical && "text-critical"),
            footnote: "Cần ưu tiên xử lý",
          },
          {
            label: "Chờ phê duyệt",
            href: "/incidents?status=awaiting_approval",
            icon: STATUS_ICON.awaiting_approval, // = badge Pending approval
            tone: "warning",
            loading: loading,
            value: stats ? stats.awaiting : "—",
            footnote: "Đề xuất chờ duyệt",
          },
          {
            label: "Đã xử lý",
            href: `/incidents?status=resolved${range === "24h" || range === "7d" ? `&range=${range}` : ""}`,
            icon: STATUS_ICON.resolved, // circle-check, chỉ viền (không tô đặc)
            tone: "success",
            loading: loading,
            value: stats ? stats.resolvedCount : "—",
            trend: stats ? trendOf(stats.resolvedCount, stats.prevResolvedCount, true) : undefined,
            footnote: stats ? (stats.prevResolvedCount === null ? rangeLabel : vsPrev) : undefined,
          },
        ]}
      />

      {/* Bố cục GIỐNG NHAU cho SRE và Team Lead; chỉ card trái hàng 2 đổi nội dung theo role.
          Hàng 2: card theo role 40% + Xu hướng sự cố 60%. Hàng 3: Chất lượng AI 30%, Phân bố trạng thái 40%, Thời gian xử lý 30%. Hàng 4: 2 card bằng nhau. */}
      {stats ? (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            {isSre ? (
              <SreWorkCard
                triage={stats.triage}
                candidates={stats.draftCandidates}
                details={details}
                ready={detailsReady}
                now={stats.ref}
              />
            ) : (
              <ProposalApprovalsCard items={stats.pendingApprovals} now={stats.ref} details={details} ready={detailsReady} />
            )}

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
                <IncidentTrendChart data={chart} />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,4fr)_minmax(0,3fr)]">
            <AiQualityCard ai={stats.ai} rangePhrase={phrase} />
            <Card className="gap-3">
              <CardHeader>
                <CardTitle className="text-base font-semibold">Phân bố trạng thái</CardTitle>
                <CardDescription>
                  {stats.inRangeTotal} incident {phrase}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <StatusBreakdown stages={stats.pipeline} total={stats.inRangeTotal} />
              </CardContent>
            </Card>
            <TimingCard timing={stats.timing} rangePhrase={phrase} />
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            {/* Trống trong khoảng đang chọn → thao tác sửa: xem toàn bộ thời gian (spec F7). */}
            <TopServicesCard services={stats.topServices} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
            <ActivityCard items={stats.activity} now={stats.ref} rangeLabel={rangeLabel} onShowAllTime={showAllTime} />
          </div>
        </>
      ) : loading ? (
        <>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <LoadingCard rows={4} />
            <LoadingCard rows={4} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,4fr)_minmax(0,3fr)]">
            <LoadingCard rows={3} />
            <LoadingCard rows={3} />
            <LoadingCard rows={3} />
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
