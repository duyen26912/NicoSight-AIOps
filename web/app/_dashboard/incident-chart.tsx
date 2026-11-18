"use client";

// Biểu đồ "Incident theo thời gian" (template: Sales Overview) — shadcn Chart + recharts.
// Chiều cao theo khung cha (desktop: ô lưới; mobile: h-64). Chú thích màu nằm ở header card (ChartLegendInline).
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { cn } from "@/lib/utils";

import type { ChartPoint } from "./data";

const config = {
  opened: { label: "Incident mới", color: "var(--chart-1)" },
  resolved: { label: "Đã xử lý", color: "var(--chart-5)" },
} satisfies ChartConfig;

/** Chú thích gọn cho header card — thay cho ChartLegend bên dưới biểu đồ (tiết kiệm chiều cao). */
export function ChartLegendInline() {
  return (
    <ul className="flex items-center gap-3 text-xs text-muted-foreground">
      {Object.entries(config).map(([key, c]) => (
        <li key={key} className="flex items-center gap-1.5">
          <span className="size-2 rounded-[2px]" style={{ background: c.color }} aria-hidden />
          {c.label}
        </li>
      ))}
    </ul>
  );
}

export function IncidentChart({ data, className }: { data: ChartPoint[]; className?: string }) {
  return (
    <ChartContainer config={config} className={cn("aspect-auto h-64 w-full", className)}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <defs>
          <linearGradient id="fill-opened" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="var(--color-opened)" stopOpacity={0.28} />
            <stop offset="95%" stopColor="var(--color-opened)" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={24} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tickMargin={8} width={40} />
        <ChartTooltip cursor={{ strokeDasharray: "4 4" }} content={<ChartTooltipContent indicator="dot" />} />
        <Area
          dataKey="opened"
          type="monotone"
          stroke="var(--color-opened)"
          strokeWidth={2.5}
          fill="url(#fill-opened)"
          activeDot={{ r: 5, strokeWidth: 2, fill: "var(--background)" }}
        />
        <Area
          dataKey="resolved"
          type="monotone"
          stroke="var(--color-resolved)"
          strokeWidth={2}
          strokeDasharray="5 4"
          fill="transparent"
          activeDot={{ r: 4 }}
        />
      </AreaChart>
    </ChartContainer>
  );
}
