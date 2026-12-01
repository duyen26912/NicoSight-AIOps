"use client";

// Lượng sự kiện audit theo thời gian (Grafana Explore "log volume"): cột chồng OK / Bị chặn / Lỗi, màu = badge Kết quả.
// Bấm một cột → lọc bảng theo khoảng thời gian của cột đó (bấm lại cột đang chọn để bỏ).
import { Bar, BarChart, CartesianGrid, Cell, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

import type { VolumeBucket } from "./insights";

const config = {
  ok: { label: "Thành công", color: "var(--success)" },
  blocked: { label: "Bị chặn", color: "var(--critical)" },
  error: { label: "Lỗi", color: "var(--high)" },
} satisfies ChartConfig;

const KEYS = ["ok", "blocked", "error"] as const;

export function VolumeLegend() {
  return (
    <ul className="flex items-center gap-4 text-xs text-muted-foreground">
      {KEYS.map((k) => (
        <li key={k} className="flex items-center gap-1.5">
          <span className="size-2 rounded-full" style={{ background: config[k].color }} aria-hidden />
          {config[k].label}
        </li>
      ))}
    </ul>
  );
}

export function VolumeChart({
  data,
  selected,
  onSelect,
}: {
  data: VolumeBucket[];
  /** `start` của cột đang chọn (đang lọc bảng), null = không chọn. */
  selected: number | null;
  onSelect: (bucket: VolumeBucket | null) => void;
}) {
  return (
    <ChartContainer config={config} className="aspect-auto h-40 w-full [&_.recharts-cartesian-axis-tick_text]:font-mono">
      <BarChart
        data={data}
        margin={{ top: 12, right: 8, left: 0, bottom: 0 }}
        barCategoryGap="20%"
        onClick={(state) => {
          const i = typeof state?.activeTooltipIndex === "number" ? state.activeTooltipIndex : Number(state?.activeTooltipIndex);
          const b = Number.isFinite(i) ? data[i] : undefined;
          if (!b) return;
          onSelect(selected === b.start ? null : b);
        }}
        className="cursor-pointer"
      >
        <CartesianGrid vertical={false} stroke="var(--border)" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={24} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tickMargin={8} width={32} />
        <ChartTooltip cursor={{ fill: "var(--muted)", opacity: 0.6 }} content={<ChartTooltipContent indicator="dot" />} />
        {KEYS.map((k, idx) => (
          <Bar key={k} dataKey={k} stackId="v" fill={`var(--color-${k})`} radius={idx === KEYS.length - 1 ? [3, 3, 0, 0] : 0} maxBarSize={28}>
            {data.map((b) => (
              <Cell key={b.start} fillOpacity={selected === null || selected === b.start ? 1 : 0.3} />
            ))}
          </Bar>
        ))}
      </BarChart>
    </ChartContainer>
  );
}
