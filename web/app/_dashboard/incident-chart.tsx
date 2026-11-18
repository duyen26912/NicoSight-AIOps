"use client";

// Biểu đồ của Tổng quan (template: Incident Trends + Phân bố trạng thái) — shadcn Chart + recharts, màu theo token.
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { cn } from "@/lib/utils";

import type { ChartPoint, PipelineStage } from "./data";

const trendConfig = {
  opened: { label: "Incident mới", color: "var(--chart-1)" },
  resolved: { label: "Đã xử lý", color: "var(--chart-5)" },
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
    <ChartContainer config={trendConfig} className={cn("aspect-auto h-56 w-full", className)}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -20, bottom: 0 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={16} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tickMargin={8} width={40} />
        <ChartTooltip cursor={{ fill: "var(--muted)", opacity: 0.6 }} content={<ChartTooltipContent indicator="dot" />} />
        <Bar dataKey="opened" fill="var(--color-opened)" radius={[4, 4, 0, 0]} maxBarSize={22} />
        <Bar dataKey="resolved" fill="var(--color-resolved)" radius={[4, 4, 0, 0]} maxBarSize={22} />
      </BarChart>
    </ChartContainer>
  );
}

/** Màu từng giai đoạn trong vòng tròn trạng thái (token semantic). */
export const STAGE_COLOR: Record<string, string> = {
  triage: "var(--muted-foreground)",
  uncertain: "var(--warning)",
  awaiting: "var(--high)",
  executing: "var(--info)",
  resolved: "var(--success)",
  closed: "var(--critical)",
};

export function StatusDonut({ stages, total }: { stages: PipelineStage[]; total: number }) {
  const config = Object.fromEntries(stages.map((s) => [s.key, { label: s.label, color: STAGE_COLOR[s.key] }])) satisfies ChartConfig;
  const data = stages.filter((s) => s.count > 0).map((s) => ({ key: s.key, label: s.label, count: s.count }));
  return (
    <div className="relative size-36 shrink-0">
      <ChartContainer config={config} className="aspect-square size-36">
        <PieChart>
          <ChartTooltip content={<ChartTooltipContent nameKey="key" hideLabel />} />
          {data.length ? (
            <Pie data={data} dataKey="count" nameKey="key" innerRadius={48} outerRadius={66} paddingAngle={data.length > 1 ? 2 : 0} strokeWidth={0}>
              {data.map((d) => (
                <Cell key={d.key} fill={STAGE_COLOR[d.key]} />
              ))}
            </Pie>
          ) : (
            <Pie data={[{ key: "empty", count: 1 }]} dataKey="count" innerRadius={48} outerRadius={66} fill="var(--muted)" strokeWidth={0} isAnimationActive={false} />
          )}
        </PieChart>
      </ChartContainer>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-2xl font-semibold tracking-tight tabular-nums">{total}</span>
        <span className="text-xs text-muted-foreground">Incidents</span>
      </div>
    </div>
  );
}
