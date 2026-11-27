"use client";

// Biểu đồ của Tổng quan: xu hướng sự cố (biểu đồ chính, cột) + phân bố trạng thái (biểu đồ tròn + danh sách).
// Xu hướng: "Incident mới" = màu nhấn, "Đã xử lý" = xanh lá nhạt. Phân bố trạng thái: dải xanh tuần tự nhạt → đậm
// theo thứ tự quy trình (Mới / chẩn đoán → … → Thất bại / đóng), token --blue-1 … --blue-6 trong globals.css.
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { cn } from "@/lib/utils";

import type { ChartPoint, PipelineStage } from "./data";

const trendConfig = {
  opened: { label: "Incident mới", color: "var(--chart-1)" },
  resolved: { label: "Đã xử lý", color: "var(--success)" },
} satisfies ChartConfig;

/** Chú thích màu (đặt ở header card như template). */
export function TrendLegend() {
  return (
    <ul className="flex items-center gap-4 text-xs text-muted-foreground">
      {Object.entries(trendConfig).map(([key, c]) => (
        <li key={key} className="flex items-center gap-1.5">
          <span className="size-2 rounded-full" style={{ background: c.color }} aria-hidden />
          {c.label}
        </li>
      ))}
    </ul>
  );
}

export function IncidentTrendChart({ data, className }: { data: ChartPoint[]; className?: string }) {
  return (
    <ChartContainer config={trendConfig} className={cn("aspect-auto h-60 w-full [&_.recharts-cartesian-axis-tick_text]:font-mono", className)}>
      {/* top 16 / left 0: nhãn trục trên cùng (vd. "4") và cột số trục dọc không bị cắt mép. */}
      <BarChart data={data} margin={{ top: 16, right: 8, left: 0, bottom: 0 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid vertical={false} stroke="var(--border)" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={16} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tickMargin={8} width={32} />
        <ChartTooltip cursor={{ fill: "var(--muted)", opacity: 0.6 }} content={<ChartTooltipContent indicator="dot" />} />
        <Bar dataKey="opened" fill="var(--color-opened)" radius={[4, 4, 0, 0]} maxBarSize={22} />
        <Bar dataKey="resolved" fill="var(--color-resolved)" fillOpacity={0.55} radius={[4, 4, 0, 0]} maxBarSize={22} />
      </BarChart>
    </ChartContainer>
  );
}

/** Màu từng giai đoạn: một dải xanh từ nhạt tới đậm theo thứ tự quy trình (đẹp, dịu, không cạnh tranh với badge). */
export const STAGE_COLOR: Record<string, string> = {
  triage: "var(--blue-1)",
  uncertain: "var(--blue-2)",
  awaiting: "var(--blue-3)",
  executing: "var(--blue-4)",
  resolved: "var(--blue-5)",
  closed: "var(--blue-6)",
};

function StatusDonut({ stages, total }: { stages: PipelineStage[]; total: number }) {
  const config = Object.fromEntries(stages.map((s) => [s.key, { label: s.label, color: STAGE_COLOR[s.key] }])) satisfies ChartConfig;
  const data = stages.filter((s) => s.count > 0).map((s) => ({ key: s.key, label: s.label, count: s.count }));
  return (
    <div className="relative size-36 shrink-0">
      <ChartContainer config={config} className="aspect-square size-36">
        <PieChart>
          <ChartTooltip content={<ChartTooltipContent nameKey="key" hideLabel />} />
          {data.length ? (
            <Pie
              data={data}
              dataKey="count"
              nameKey="key"
              innerRadius={50}
              outerRadius={70}
              paddingAngle={data.length > 1 ? 2 : 0}
              cornerRadius={3}
              stroke="var(--card)"
              strokeWidth={2}
            >
              {data.map((d) => (
                <Cell key={d.key} fill={STAGE_COLOR[d.key]} />
              ))}
            </Pie>
          ) : (
            <Pie data={[{ key: "empty", count: 1 }]} dataKey="count" innerRadius={50} outerRadius={70} fill="var(--muted)" strokeWidth={0} isAnimationActive={false} />
          )}
        </PieChart>
      </ChartContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl leading-none font-semibold tracking-tight tabular-nums">{total}</span>
        <span className="mt-1 text-xs text-muted-foreground">incident</span>
      </div>
    </div>
  );
}

/**
 * Phân bố trạng thái: biểu đồ tròn bên trái, danh sách nhãn, số, % bên phải (card 1/3 hàng 3 Tổng quan).
 * Chỉ khi card quá hẹp (container < 17rem, vd. màn điện thoại xoay dọc) mới xếp danh sách xuống dưới.
 */
export function StatusBreakdown({ stages, total }: { stages: PipelineStage[]; total: number }) {
  const pct = (n: number) => (total ? Math.round((n / total) * 100) : 0);
  return (
    <div className="@container">
      <div className="flex flex-col items-center gap-5 @[17rem]:flex-row">
        <StatusDonut stages={stages} total={total} />
        <ul className="w-full min-w-0 flex-1 space-y-2 text-[13px]">
          {stages.map((s) => (
            <li key={s.key} className="flex items-center gap-2">
              <span className="size-2.5 shrink-0 rounded-full" style={{ background: STAGE_COLOR[s.key] }} aria-hidden />
              <span className="min-w-0 flex-1 truncate text-muted-foreground" title={s.label}>
                {s.label}
              </span>
              <span className="font-medium tabular-nums">{s.count}</span>
              <span className="w-9 shrink-0 text-right font-mono text-xs text-muted-foreground tabular-nums">{pct(s.count)}%</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
