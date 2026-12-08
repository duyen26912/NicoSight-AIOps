// Thẻ KPI dùng chung (Incident, Audit, Chi phí LLM, Kho tri thức, Đánh giá, Chaos) và ô icon theo tông màu.
import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { InfoHint } from "@/components/info-hint";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type Tone = "primary" | "info" | "success" | "warning" | "critical" | "high" | "progress" | "violet" | "neutral";

/** Ô icon nền nhạt + chữ đậm cùng tông (template: ô vuông bo góc chứa icon). */
const TONE_TILE: Record<Tone, string> = {
  primary: "bg-primary/10 text-primary",
  info: "bg-info/10 text-info",
  success: "bg-success/10 text-success",
  warning: "bg-warning/10 text-warning",
  critical: "bg-critical/10 text-critical",
  high: "bg-high/10 text-high",
  progress: "bg-progress/10 text-progress",
  violet: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  neutral: "bg-muted text-muted-foreground",
};

/** Màu đặc của vạch ở mép thẻ, cùng tông với ô icon. */
const TONE_SOLID: Record<Tone, string> = {
  primary: "bg-primary text-primary-foreground",
  info: "bg-info text-info-foreground",
  success: "bg-success text-success-foreground",
  warning: "bg-warning text-warning-foreground",
  critical: "bg-critical text-critical-foreground",
  high: "bg-high text-high-foreground",
  progress: "bg-progress text-progress-foreground",
  violet: "bg-violet-600 text-white dark:bg-violet-400",
  neutral: "bg-muted-foreground text-card",
};

export function IconTile({
  icon: Icon,
  tone = "primary",
  className,
  iconClassName,
}: {
  icon: LucideIcon;
  tone?: Tone;
  className?: string;
  /** Kiểu riêng của icon (vd. circle-check tô đặc cho Resolved). */
  iconClassName?: string;
}) {
  return (
    <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-lg", TONE_TILE[tone], className)} aria-hidden>
      <Icon className={cn("size-5", iconClassName)} />
    </span>
  );
}

/** Thẻ KPI nhỏ: tiêu đề, nút ⓘ (giải thích), con số. Trang Nhật ký audit thêm `note` dưới số, ô icon tròn bên phải và vạch màu ở mép trái. */
export function StatCard({
  label,
  value,
  hint,
  note,
  icon,
  tone = "primary",
  loading = false,
  className,
  valueClassName,
  href,
  onClick,
  pressed,
}: {
  label: string;
  value: ReactNode;
  /** Chú thích của chỉ số, hiện khi mở nút ⓘ. */
  hint?: ReactNode;
  /** Dòng chú thích dưới con số. */
  note?: string;
  /** Icon trong ô tròn màu `tone`, canh giữa bên phải thẻ; kèm vạch cùng màu ở mép trái. */
  icon?: LucideIcon;
  tone?: Tone;
  loading?: boolean;
  className?: string;
  valueClassName?: string;
  /** Bấm cả thẻ để mở danh sách đã lọc (Grafana Stat panel link). */
  href?: string;
  /** Bấm cả thẻ để chạy một thao tác (vd. áp bộ lọc ngay trên trang); `pressed` = đang được chọn. */
  onClick?: () => void;
  pressed?: boolean;
}) {
  const card = (
    <Card className={cn("relative h-full flex-row items-center justify-between gap-3 p-4 transition-colors sm:p-4", icon && "pl-7.5 sm:pl-7.5 @max-[56rem]/stats:pr-2 @max-[56rem]/stats:pl-3.5", className)}>
      <div className="flex min-w-0 flex-1 flex-col justify-between gap-3 self-stretch">
        <div className="flex min-w-0 items-start gap-1">
          <h2 className="min-w-0 text-base leading-6 font-semibold text-foreground">{label}</h2>
          {/* z-10: nằm trên lớp bấm cả thẻ. */}
          {hint ? (
            <InfoHint title={label} className="relative z-10">
              {hint}
            </InfoHint>
          ) : null}
        </div>
        <div className={cn("relative", icon && "sm:pr-12 @max-[56rem]/stats:pr-0")}>
          {/* Vạch ở mép thẻ (bù đúng pl-5), canh giữa theo hàng con số. */}
          {icon ? <span className={cn("absolute top-1/2 -left-7.5 @max-[56rem]/stats:-left-3.5 h-10 w-1 -translate-y-1/2 rounded-r-full", TONE_SOLID[tone])} aria-hidden /> : null}
          {loading ? (
            <Skeleton className="h-8 w-16" />
          ) : (
            <div className={cn("text-2xl leading-8 font-semibold tracking-tight text-foreground tabular-nums sm:text-[2rem]", valueClassName)}>{value}</div>
          )}
        </div>
        {note ? (
          <p className="truncate text-xs text-muted-foreground @max-[66rem]/stats:whitespace-normal" title={note}>
            {note}
          </p>
        ) : null}
      </div>
      {icon ? <IconTile icon={icon} tone={tone} className="absolute top-1/2 right-4 size-10 -translate-y-1/2 rounded-full max-sm:hidden @max-[56rem]/stats:hidden" iconClassName="size-4.5" /> : null}
    </Card>
  );
  if (!onClick && !href) return card;
  // Lớp bấm phủ lên thẻ (không bọc thẻ) để nút ⓘ không bị lồng trong nút / liên kết khác.
  const overlay = "absolute inset-0 rounded-xl outline-none hover:bg-foreground/[0.03] focus-visible:ring-3 focus-visible:ring-ring/50";
  return (
    <div className="relative h-full">
      {card}
      {onClick ? (
        <button
          type="button"
          onClick={onClick}
          aria-pressed={pressed}
          aria-label={`${label}: lọc theo mục này`}
          className={cn(overlay, pressed && "ring-2 ring-primary/40")}
        />
      ) : (
        <Link href={href!} aria-label={`${label}: xem danh sách`} className={overlay} />
      )}
    </div>
  );
}
