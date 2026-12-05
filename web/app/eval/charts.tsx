"use client";

// Biểu đồ trang Đánh giá (G5-45): cột nhóm AC@1 theo method kèm CI 95%, Avg@5 theo fault type.
import { Bar, BarChart, CartesianGrid, ErrorBar, ReferenceLine, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

import { formatCi, formatScore, type FaultRow, type HeroBar } from "./display";

const SERVICE_COLOR = "var(--chart-1)";
const FAULT_COLOR = "var(--chart-3)";

const heroConfig = {
  service: { label: "AC@1 service", color: SERVICE_COLOR },
  serviceFault: { label: "AC@1 service + fault type", color: FAULT_COLOR },
} satisfies ChartConfig;

function Legend({ items }: { items: { color: string; label: string; dashed?: boolean }[] }) {
  return (
    <ul className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          {i.dashed ? (
            <span className="w-4 border-t-2 border-dashed" style={{ borderColor: i.color }} aria-hidden />
          ) : (
            <span className="size-2 rounded-full" style={{ background: i.color }} aria-hidden />
          )}
          {i.label}
        </li>
      ))}
    </ul>
  );
}

export function HeroChart({ bars, target }: { bars: HeroBar[]; target: number }) {
  return (
    <div className="space-y-3">
      <Legend
        items={[
          { color: SERVICE_COLOR, label: heroConfig.service.label },
          { color: FAULT_COLOR, label: heroConfig.serviceFault.label },
          { color: "var(--critical)", label: `Mục tiêu PRD service + fault ≥ ${target.toFixed(2)}`, dashed: true },
        ]}
      />
      <ChartContainer
        config={heroConfig}
        className="aspect-auto h-72 w-full [&_.recharts-cartesian-axis-tick_text]:font-mono"
        role="img"
        aria-label="AC@1 service và AC@1 service + fault type của từng phương pháp, có khoảng tin cậy 95%"
      >
        <BarChart data={bars} margin={{ top: 16, right: 8, left: 0, bottom: 0 }} barCategoryGap="28%" barGap={4}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} interval={0} />
          <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickLine={false} axisLine={false} width={40} />
          <ChartTooltip
            cursor={{ fill: "var(--muted)", opacity: 0.6 }}
            content={
              <ChartTooltipContent
                formatter={(value, name, item) => {
                  const row = item.payload as HeroBar;
                  const ci = name === "service" ? row.serviceCi : row.serviceFaultCi;
                  return (
                    <div className="flex w-full justify-between gap-4">
                      <span className="text-muted-foreground">{heroConfig[name as keyof typeof heroConfig]?.label}</span>
                      <span className="font-mono font-medium tabular-nums">
                        {formatScore(Number(value))} {formatCi(ci)}
                      </span>
                    </div>
                  );
                }}
              />
            }
          />
          <Bar dataKey="service" fill="var(--color-service)" maxBarSize={36} radius={[3, 3, 0, 0]} isAnimationActive={false}>
            <ErrorBar dataKey="serviceErr" width={6} stroke="var(--foreground)" strokeWidth={1.25} isAnimationActive={false} />
          </Bar>
          <Bar
            dataKey="serviceFault"
            fill="var(--color-serviceFault)"
            maxBarSize={36}
            radius={[3, 3, 0, 0]}
            isAnimationActive={false}
          >
            <ErrorBar dataKey="serviceFaultErr" width={6} stroke="var(--foreground)" strokeWidth={1.25} isAnimationActive={false} />
          </Bar>
          <ReferenceLine y={target} stroke="var(--critical)" strokeDasharray="4 4" />
        </BarChart>
      </ChartContainer>
    </div>
  );
}

export function FaultChart({ rows, baselineLabel }: { rows: FaultRow[]; baselineLabel: string | null }) {
  const config = {
    agent: { label: "Agent", color: SERVICE_COLOR },
    baseline: { label: baselineLabel ?? "Baseline", color: "var(--seq-1)" },
  } satisfies ChartConfig;
  return (
    <div className="space-y-3">
      <Legend
        items={[
          { color: SERVICE_COLOR, label: "Agent" },
          ...(baselineLabel ? [{ color: "var(--seq-1)", label: baselineLabel }] : []),
        ]}
      />
      <ChartContainer
        config={config}
        className="aspect-auto h-52 w-full"
        role="img"
        aria-label="Avg@5 mức service theo loại lỗi, agent so với baseline mạnh nhất"
      >
        <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="24%" barGap={2}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} interval={0} />
          <YAxis domain={[0, 1]} ticks={[0, 0.5, 1]} tickLine={false} axisLine={false} width={32} />
          <ChartTooltip
            cursor={{ fill: "var(--muted)", opacity: 0.6 }}
            content={
              <ChartTooltipContent
                formatter={(value, name) => (
                  <div className="flex w-full justify-between gap-4">
                    <span className="text-muted-foreground">{config[name as keyof typeof config]?.label}</span>
                    <span className="font-mono font-medium tabular-nums">{formatScore(Number(value))}</span>
                  </div>
                )}
              />
            }
          />
          <Bar dataKey="agent" fill="var(--color-agent)" maxBarSize={20} radius={[2, 2, 0, 0]} isAnimationActive={false} />
          {baselineLabel ? (
            <Bar dataKey="baseline" fill="var(--color-baseline)" maxBarSize={20} radius={[2, 2, 0, 0]} isAnimationActive={false} />
          ) : null}
        </BarChart>
      </ChartContainer>
    </div>
  );
}
