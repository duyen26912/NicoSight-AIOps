// Ô KPI dùng chung (Dashboard, Chaos, chi tiết incident): nhãn, giá trị, icon trong ô màu theo token, chú thích.
import type { LucideIcon } from "lucide-react";
import { ArrowDownIcon, ArrowUpIcon, MinusIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type Tone = "primary" | "info" | "success" | "warning" | "critical" | "high" | "progress" | "neutral";

/** Ô icon nền nhạt + chữ đậm cùng tông (template: ô vuông bo góc chứa icon). */
const TONE_TILE: Record<Tone, string> = {
  primary: "bg-primary/10 text-primary",
  info: "bg-info/10 text-info",
  success: "bg-success/10 text-success",
  warning: "bg-warning/10 text-warning",
  critical: "bg-critical/10 text-critical",
  high: "bg-high/10 text-high",
  progress: "bg-progress/10 text-progress",
  neutral: "bg-muted text-muted-foreground",
};

export function IconTile({ icon: Icon, tone = "primary", className }: { icon: LucideIcon; tone?: Tone; className?: string }) {
  return (
    <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-lg", TONE_TILE[tone], className)} aria-hidden>
      <Icon className="size-5" />
    </span>
  );
}

export interface Trend {
  /** Vd. "+3" hoặc "18%". */
  value: string;
  direction: "up" | "down" | "flat";
  /** Hướng này là tốt (xanh) hay xấu (đỏ). Mặc định: tăng là tốt. */
  good?: boolean;
}

function TrendText({ trend }: { trend: Trend }) {
  const Icon = trend.direction === "up" ? ArrowUpIcon : trend.direction === "down" ? ArrowDownIcon : MinusIcon;
  const good = trend.good ?? trend.direction === "up";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 font-medium",
        trend.direction === "flat" ? "text-muted-foreground" : good ? "text-success" : "text-critical",
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {trend.value}
    </span>
  );
}

export function StatCard({
  label,
  value,
  icon,
  tone = "primary",
  footnote,
  trend,
  layout = "inline",
  size = "default",
  loading = false,
  className,
  valueClassName,
}: {
  label: string;
  value: ReactNode;
  icon: LucideIcon;
  tone?: Tone;
  footnote?: ReactNode;
  trend?: Trend;
  /** inline: icon bên phải nhãn · leading: icon bên trái nhãn (template Dashboard). */
  layout?: "inline" | "leading";
  size?: "default" | "sm";
  loading?: boolean;
  className?: string;
  valueClassName?: string;
}) {
  const sm = size === "sm";
  return (
    <Card size={sm ? "sm" : "default"} className={cn("gap-0 px-(--card-spacing)", className)}>
      <div className={cn("flex gap-3", layout === "leading" ? "items-center" : "items-start justify-between")}>
        {layout === "leading" ? <IconTile icon={icon} tone={tone} className="size-11" /> : null}
        <div className="min-w-0">
          <p className={cn("text-muted-foreground", sm ? "text-xs" : "text-sm")}>{label}</p>
          {loading ? (
            <Skeleton className={cn("mt-2", sm ? "h-6 w-20" : "h-8 w-16")} />
          ) : (
            <div
              className={cn(
                "mt-1 font-semibold tracking-tight text-foreground tabular-nums",
                sm ? "truncate text-lg leading-7" : "text-3xl",
                valueClassName,
              )}
            >
              {value}
            </div>
          )}
        </div>
        {layout === "inline" ? <IconTile icon={icon} tone={tone} className={sm ? "size-8 [&_svg]:size-4" : undefined} /> : null}
      </div>
      {footnote || trend ? (
        <p className={cn("flex min-w-0 flex-wrap items-center gap-x-1.5 text-muted-foreground", sm ? "mt-1 text-xs" : "mt-3 text-xs")}>
          {trend ? <TrendText trend={trend} /> : null}
          {footnote ? <span className="min-w-0 truncate">{footnote}</span> : null}
        </p>
      ) : null}
    </Card>
  );
}
