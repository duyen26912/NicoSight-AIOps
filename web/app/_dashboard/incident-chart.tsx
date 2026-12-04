"use client";

// Biểu đồ Xu hướng sự cố của Tổng quan (cột): "Incident mới" = cam hổ phách, "Đã xử lý" = xanh lá.
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { cn } from "@/lib/utils";

import type { ChartPoint } from "./data";

const trendConfig = {
  opened: { label: "Incident mới", color: "var(--trend-opened)" },
  resolved: { label: "Đã xử lý", color: "var(--trend-resolved)" },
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
        <Bar dataKey="resolved" fill="var(--color-resolved)" radius={[4, 4, 0, 0]} maxBarSize={22} />
      </BarChart>
    </ChartContainer>
  );
}
