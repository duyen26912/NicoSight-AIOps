"use client";

// Khu KPI của Tổng quan: bên trái (50%) thẻ Tổng Incidents kèm biểu đồ xu hướng và bộ lọc riêng;
// bên phải (50%) 4 thẻ gọn xếp 2 × 2. Chỉ để xem; màn hẹp hơn xl thì xếp dọc.
import {
  ArrowDownIcon,
  ArrowUpIcon,
  InfoIcon,
} from "lucide-react";
import { useId, type ReactNode } from "react";
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { Card } from "@/components/ui/card";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

import { axisTicks, formatShortDuration, TOTAL_RANGE_LABEL, type Compared, type Kpis, type TotalRange, type TotalTrend } from "./kpi";

export const KPI_CARD =
  "gap-0 rounded-[22px] p-4 ring-kpi-border shadow-[0_1px_2px_rgb(15_23_42/0.04),0_4px_16px_rgb(15_23_42/0.04)]";
const VALUE = "font-bold tracking-tight whitespace-nowrap text-kpi-text tabular-nums";

/** Nút ⓘ: rê chuột, bấm hoặc chạm đều mở lời giải thích. */
function InfoHint({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Popover>
      <PopoverTrigger
        openOnHover
        delay={100}
        aria-label={`Giải thích: ${title}`}
        className="inline-flex size-6 shrink-0 items-center justify-center rounded-full text-kpi-muted outline-none hover:text-kpi-text focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <InfoIcon className="size-4" aria-hidden />
      </PopoverTrigger>
      {/* Luôn mở xuống dưới, mép trái thẳng nút ⓘ và trải sang phải; sát mép màn hình thì chỉ dịch ngang. */}
      <PopoverContent align="start" side="bottom" collisionAvoidance={{ side: "none", align: "shift" }} className="w-72 rounded-xl p-3 text-sm leading-relaxed">
        {children}
      </PopoverContent>
    </Popover>
  );
}

/** Tiêu đề thẻ kèm nút ⓘ, luôn đúng một dòng (dài quá thì cắt "…") để các thẻ không lệch hàng. */
export function CardHeading({ title, hint }: { title: string; hint: ReactNode }) {
  return (
    <div className="flex min-w-0 items-start gap-1">
      <h2 className="min-w-0 truncate text-base leading-6 font-semibold text-kpi-text" title={title}>
        {title}
      </h2>
      <InfoHint title={title}>{hint}</InfoHint>
    </div>
  );
}

/**
 * Huy hiệu so sánh với kỳ trước (mũi tên chỉ nằm trong huy hiệu). Cả năm chỉ số (số incident, MTTR, MTTD-AI) tăng đều
 * là xấu: tăng đỏ, giảm xanh lá, 0% xám.
 * Kỳ trước bằng 0 mà kỳ này có → "Mới"; không so được → "—" xám, không bao giờ tự điền tỉ lệ.
 */
function ChangeBadge({ data }: { data: Compared }) {
  const base = "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-sm leading-none font-semibold tabular-nums @max-[13.5rem]:px-1.5";
  if (data.pct === null && !data.isNew) {
    return (
      <span className={cn(base, "bg-muted text-muted-foreground")} title="Chưa đủ dữ liệu để so với kỳ trước">
        <span aria-hidden>—</span>
        <span className="sr-only">chưa so được với kỳ trước</span>
      </span>
    );
  }
  const dir = data.isNew ? 1 : Math.sign(data.pct!);
  const Icon = dir > 0 ? ArrowUpIcon : dir < 0 ? ArrowDownIcon : null; // 0%: chỉ có số, không icon
  return (
    <span className={cn(base, dir === 0 ? "bg-muted text-muted-foreground" : dir > 0 ? "bg-kpi-bad-bg text-kpi-bad" : "bg-kpi-good-bg text-kpi-good")}>
      {Icon ? <Icon className="size-3.5" aria-hidden /> : null}
      <span className="sr-only">{dir > 0 ? "tăng" : dir < 0 ? "giảm" : "không đổi"} </span>
      {data.isNew ? "Mới" : `${Math.abs(data.pct!)}%`}
    </span>
  );
}

/** Dòng dưới con số của thẻ nhỏ: luôn đúng một dòng. Huy hiệu rồi tới mốc so sánh; không có số trong kỳ thì chỉ có câu báo. */
function Comparison({ data, period }: { data: Compared; period: string | null }) {
  const note = data.value === null ? "Chưa có dữ liệu trong kỳ" : period === null ? "Không có kỳ trước để so" : `so với ${period} trước`;
  return (
    // Thẻ hẹp (desktop nhỏ): siết khoảng cách và lấn 8px lề phải để huy hiệu và chữ vẫn chung một dòng.
    <p className="flex min-w-0 items-center gap-x-2 text-sm font-normal text-muted-foreground @max-[13.5rem]:-mr-2 @max-[13.5rem]:gap-x-1">
      {data.value === null ? null : <ChangeBadge data={data} />}
      <span className="truncate" title={note}>
        {note}
      </span>
    </p>
  );
}

const chartConfig = { count: { label: "Incident mới", color: "var(--kpi-blue)" } } satisfies ChartConfig;

function TotalCard({
  total,
  range,
  onRangeChange,
  loading,
}: {
  total: TotalTrend | null;
  range: TotalRange;
  onRangeChange: (r: TotalRange) => void;
  loading: boolean;
}) {
  const fill = useId();
  const yTicks = axisTicks(Math.max(0, ...(total?.points.map((p) => p.count) ?? [])));
  return (
    // Desktop: cao cố định 308px (bằng thẻ "Xu hướng sự cố"), biểu đồ lấp phần còn lại; màn hẹp hơn thì cao theo nội dung.
    <Card className={cn(KPI_CARD, "xl:h-77")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <CardHeading
          title="Tổng Incidents"
          hint="Tổng số incident được tạo trong khoảng thời gian đã chọn, so với khoảng thời gian trước đó. Hiển thị “Mới” nếu trước đó chưa có incident. Mỗi điểm trên biểu đồ tương ứng 24 giờ."
        />
        <Select value={range} onValueChange={(v) => v && onRangeChange(v as TotalRange)} items={TOTAL_RANGE_LABEL}>
          <SelectTrigger className="w-36 bg-card data-[size=default]:h-9" aria-label="Kỳ của Tổng Incidents">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(Object.keys(TOTAL_RANGE_LABEL) as TotalRange[]).map((r) => (
              <SelectItem key={r} value={r}>
                {TOTAL_RANGE_LABEL[r]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Số lớn bên trái, huy hiệu sát mép phải, ngay dưới ô chọn kỳ. */}
      {/* Từ sm ô chọn nằm cùng hàng tiêu đề và cao hơn 6px: kéo hàng số lên bù, huy hiệu vẫn cách ô chọn 12px. */}
      <div className="flex min-h-13 items-start justify-between gap-4 sm:-mt-1.5">
        {loading ? <Skeleton className="h-10 w-28" /> : <span className={cn(VALUE, "text-[2.5rem]/none")}>{total ? total.value : "—"}</span>}
        {total ? (
          <span className="mt-3 flex sm:mt-4.5">
            <ChangeBadge data={total} />
          </span>
        ) : null}
      </div>

      <div className="relative mt-2 min-h-52 flex-1 xl:min-h-0">
        {total ? (
          <ChartContainer
            config={chartConfig}
            className="absolute inset-0 aspect-auto text-xs"
            role="img"
            aria-label={`Incident mới theo ngày, ${TOTAL_RANGE_LABEL[range]}: ${total.points.map((p) => `${p.label} ${p.count}`).join(", ")}`}
          >
            <AreaChart data={total.points} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--color-count)" stopOpacity={0.24} />
                  <stop offset="100%" stopColor="var(--color-count)" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} stroke="var(--kpi-border)" />
              <XAxis dataKey="label" ticks={total.ticks} interval={0} tickLine={false} axisLine={false} tickMargin={6} height={24} padding={{ left: 16, right: 20 }} />
              <YAxis domain={[0, yTicks[4]]} ticks={yTicks} interval={0} tickLine={false} axisLine={false} tickMargin={6} width={32} />
              <ChartTooltip content={<ChartTooltipContent indicator="dot" />} />
              <Area isAnimationActive={false} dataKey="count" type="monotone" stroke="var(--color-count)" strokeWidth={2.5} fill={`url(#${fill})`} activeDot={{ r: 5 }} />
            </AreaChart>
          </ChartContainer>
        ) : (
          <Skeleton className="absolute inset-0" />
        )}
      </div>
    </Card>
  );
}

/**
 * Thẻ nhỏ. Cả bốn dùng chung một khung xếp từ trên xuống: tiêu đề 24px, số 48px, dòng so sánh 24px, cách nhau 12px
 * (desktop: 8px và 10px, để 2 hàng thẻ cộng khoảng hở vừa đúng 308px của thẻ bên trái).
 * Mỗi hàng cao cố định nên số và dòng so sánh luôn thẳng hàng giữa các thẻ, dù nội dung thế nào.
 */
function SmallCard({
  title,
  hint,
  data,
  period,
  format = String,
  valueClassName,
  loading,
}: {
  title: string;
  hint: ReactNode;
  data: Compared | undefined;
  period: string | null;
  format?: (v: number) => string;
  valueClassName?: string;
  loading: boolean;
}) {
  return (
    <Card className={cn(KPI_CARD, "@container gap-3 xl:gap-2")}>
      <CardHeading title={title} hint={hint} />
      <div className="grid grid-cols-[minmax(0,1fr)] grid-rows-[3rem_1.5rem] gap-y-3 xl:gap-y-2.5">
        <div className="flex items-center">
          {loading ? (
            <Skeleton className="h-10 w-24" />
          ) : !data || data.value === null ? (
            // Không có dữ liệu: chỉ một gạch ngang, đứng đúng chỗ của con số.
            <span className="text-[1.25rem]/none font-semibold text-kpi-muted">—</span>
          ) : (
            <span className={cn(VALUE, "text-[2rem]/none", valueClassName)}>{format(data.value)}</span>
          )}
        </div>
        {data ? <Comparison data={data} period={period} /> : null}
      </div>
    </Card>
  );
}

export function KpiSection({
  total,
  totalRange,
  onTotalRangeChange,
  kpis,
  period,
  loading,
}: {
  total: TotalTrend | null;
  totalRange: TotalRange;
  onTotalRangeChange: (r: TotalRange) => void;
  kpis: Kpis | null;
  /** Độ dài kỳ so sánh của 4 thẻ nhỏ (vd. "7 ngày"); null = "Toàn bộ", không có kỳ trước. */
  period: string | null;
  loading: boolean;
}) {
  const shared = { period, loading };
  return (
    <section aria-label="Chỉ số chính" className="grid gap-4 xl:grid-cols-2">
      <TotalCard total={total} range={totalRange} onRangeChange={onTotalRangeChange} loading={loading} />
      <div className="grid gap-4 sm:grid-cols-2">
        <SmallCard
          {...shared}
          title="Incident nghiêm trọng"
          valueClassName={kpis?.critical.value ? "text-kpi-bad" : undefined}
          hint="Số incident mức Critical đang mở, so với số lượng tại thời điểm bắt đầu khoảng thời gian đã chọn."
          data={kpis?.critical}
        />
        <SmallCard
          {...shared}
          title="Incident đang mở"
          hint="Số incident chưa được xử lý hoàn tất tại thời điểm hiện tại, so với số lượng tại thời điểm bắt đầu khoảng thời gian đã chọn."
          data={kpis?.open}
        />
        <SmallCard
          {...shared}
          title="MTTR"
          hint="Thời gian trung bình từ khi incident được tạo đến khi được xử lý hoàn tất, tính trên các incident đã đóng trong khoảng thời gian đã chọn."
          data={kpis?.mttr}
          format={formatShortDuration}
        />
        <SmallCard
          {...shared}
          title="MTTD-AI"
          hint="Thời gian trung bình từ khi incident được tạo đến khi AI hoàn thành chẩn đoán lần đầu."
          data={kpis?.mttd}
          format={formatShortDuration}
        />
      </div>
    </section>
  );
}
