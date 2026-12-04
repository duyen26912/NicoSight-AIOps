"use client";

// Chi tiêu theo ngày: cột chồng theo thành phần, đường ngân sách ngày khi thang đo còn đọc được.
import { Bar, BarChart, CartesianGrid, ReferenceLine, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

import { COMPONENT_COLOR, COMPONENT_LABEL, COMPONENTS, formatUsd, type DailyBudgetView, type DayPoint } from "./display";

const config = Object.fromEntries(
  COMPONENTS.map((c) => [c, { label: COMPONENT_LABEL[c], color: COMPONENT_COLOR[c] }]),
) satisfies ChartConfig;

export function DailyCostChart({ data, budget }: { data: DayPoint[]; budget: DailyBudgetView | null }) {
  const used = COMPONENTS.filter((c) => data.some((d) => d[c] > 0));
  const line = budget?.showLine ? budget.budget : null;
  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        {used.map((c) => (
          <li key={c} className="flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: COMPONENT_COLOR[c] }} aria-hidden />
            {COMPONENT_LABEL[c]}
          </li>
        ))}
        {line !== null ? (
          <li className="flex items-center gap-1.5">
            <span className="w-4 border-t-2 border-dashed border-critical" aria-hidden />
            Ngân sách ngày
          </li>
        ) : null}
      </ul>
      <ChartContainer config={config} className="aspect-auto h-64 w-full [&_.recharts-cartesian-axis-tick_text]:font-mono">
        <BarChart data={data} margin={{ top: 16, right: 8, left: 0, bottom: 0 }} barCategoryGap="24%">
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={16} />
          <YAxis
            tickLine={false}
            axisLine={false}
            tickMargin={8}
            width={72}
            tickFormatter={(v: number) => formatUsd(v)}
            // Có đường ngân sách thì nới trục cho đường nằm trong khung; không thì để recharts chia mốc tròn.
            domain={[0, line === null ? "auto" : (max: number) => Math.max(max, line) * 1.05]}
          />
          <ChartTooltip
            cursor={{ fill: "var(--muted)", opacity: 0.6 }}
            content={
              <ChartTooltipContent
                formatter={(value, name) => (
                  <div className="flex w-full justify-between gap-4">
                    <span className="text-muted-foreground">{config[String(name)]?.label}</span>
                    <span className="font-mono font-medium tabular-nums">{formatUsd(Number(value))}</span>
                  </div>
                )}
              />
            }
          />
          {used.map((c) => (
            <Bar key={c} dataKey={c} stackId="cost" fill={`var(--color-${c})`} maxBarSize={32} isAnimationActive={false} />
          ))}
          {line !== null ? <ReferenceLine y={line} stroke="var(--critical)" strokeDasharray="4 4" /> : null}
        </BarChart>
      </ChartContainer>
    </div>
  );
}
