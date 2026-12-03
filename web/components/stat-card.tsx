// Ô KPI dùng chung (Dashboard, Chaos, chi tiết incident): nhãn, giá trị, icon trong ô màu theo token, chú thích.
// layout "figure" (Tổng quan): nhãn + icon nhỏ (16px, cùng icon / màu với badge trạng thái tương ứng, không ô nền),
// con số, mức thay đổi kèm mốc so sánh — không sparkline.
import type { LucideIcon } from "lucide-react";
import { ArrowDownIcon, ArrowUpIcon, MinusIcon } from "lucide-react";
import Link from "next/link";
import { useId, type ReactNode } from "react";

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

export interface Trend {
  /** Vd. "+3" hoặc "18%". */
  value: string;
  direction: "up" | "down" | "flat";
  /** Hướng này là tốt (xanh) hay xấu (đỏ). Mặc định: tăng là tốt. */
  good?: boolean;
}

function TrendText({ trend, onAccent = false }: { trend: Trend; onAccent?: boolean }) {
  const Icon = trend.direction === "up" ? ArrowUpIcon : trend.direction === "down" ? ArrowDownIcon : MinusIcon;
  const good = trend.good ?? trend.direction === "up";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 font-medium",
        onAccent
          ? "-my-0.5 rounded-md bg-active-foreground/20 px-1.5 py-0.5 text-active-foreground" // -my bù py: khung chip không làm thẻ cao thêm
          : trend.direction === "flat"
            ? "text-muted-foreground"
            : good
              ? "text-success"
              : "text-critical",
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
  iconClassName,
  tone = "primary",
  footnote,
  trend,
  layout = "inline",
  size = "default",
  loading = false,
  className,
  valueClassName,
  href,
  onClick,
  pressed,
  active = false,
}: {
  label: string;
  value: ReactNode;
  /** Bắt buộc với layout "inline"; layout "figure": icon 16px cạnh nhãn (tuỳ chọn). */
  icon?: LucideIcon;
  /** Kiểu riêng của icon (vd. circle-check tô đặc). layout "figure": cả màu icon; layout "inline": màu theo `tone`. */
  iconClassName?: string;
  tone?: Tone;
  footnote?: ReactNode;
  trend?: Trend;
  /** inline: icon trong ô màu bên phải nhãn · figure: chỉ nhãn, con số, thay đổi (Chaos). */
  layout?: "inline" | "figure";
  size?: "default" | "sm";
  loading?: boolean;
  className?: string;
  valueClassName?: string;
  /** Bấm cả thẻ để mở danh sách đã lọc (Grafana Stat panel link). */
  href?: string;
  /** Bấm cả thẻ để chạy một thao tác (vd. áp bộ lọc ngay trên trang); `pressed` = đang được chọn. */
  onClick?: () => void;
  pressed?: boolean;
  /**
   * Thẻ đang được chọn (4 thẻ KPI Tổng quan): nền đen / xám đậm (`bg-active`), chữ trắng.
   * Có `href` + `onClick`: bấm thẻ CHƯA chọn thì chỉ chọn (không mở link), bấm thẻ ĐANG chọn thì mở danh sách.
   */
  active?: boolean;
}) {
  const sm = size === "sm";
  const hintId = useId();
  if (layout === "figure") {
    const FigureIcon = icon;
    return (
      <Card className={cn("gap-0 px-(--card-spacing)", className)}>
        <div className="flex items-center justify-between gap-3">
          <p className="truncate text-sm text-muted-foreground" title={label}>
            {label}
          </p>
          {FigureIcon ? <FigureIcon className={cn("size-4 shrink-0 text-muted-foreground", iconClassName)} aria-hidden /> : null}
        </div>
        {loading ? (
          <Skeleton className="mt-3 h-8 w-16" />
        ) : (
          <div className={cn("mt-2 text-[2rem] leading-none font-medium text-foreground tabular-nums", valueClassName)}>{value}</div>
        )}
        {footnote || trend ? (
          <p className="mt-3 flex min-w-0 items-center gap-x-1.5 text-xs whitespace-nowrap text-muted-foreground">
            {trend ? <TrendText trend={trend} /> : null}
            {footnote ? <span className="min-w-0 truncate">{footnote}</span> : null}
          </p>
        ) : null}
      </Card>
    );
  }
  const card = (
    <Card
      size={sm ? "sm" : "default"}
      className={cn(
        "gap-0 px-(--card-spacing) transition-colors duration-300",
        className,
        active && "bg-active text-active-foreground ring-active",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className={cn("truncate", active ? "text-active-foreground/85" : "text-muted-foreground", sm ? "text-xs" : "text-sm")} title={label}>
            {label}
          </p>
          {loading ? (
            <Skeleton className={cn("mt-2", sm ? "h-6 w-20" : "h-8 w-16")} />
          ) : (
            <div
              className={cn(
                "mt-1 font-semibold tracking-tight text-foreground tabular-nums",
                sm ? "truncate text-lg leading-7" : "text-3xl",
                valueClassName,
                active && "text-active-foreground",
              )}
            >
              {value}
            </div>
          )}
        </div>
        {icon ? (
          <IconTile
            icon={icon}
            tone={tone}
            iconClassName={iconClassName}
            className={cn(sm && "size-8 [&_svg]:size-4", active && "bg-active-foreground text-active")}
          />
        ) : null}
      </div>
      {footnote || trend ? (
        <p
          className={cn(
            "flex min-w-0 items-center gap-x-1.5 text-xs whitespace-nowrap",
            active ? "text-active-foreground/85" : "text-muted-foreground",
            sm ? "mt-1" : "mt-3",
          )}
        >
          {trend ? <TrendText trend={trend} onAccent={active} /> : null}
          {footnote ? <span className="min-w-0 truncate">{footnote}</span> : null}
        </p>
      ) : null}
    </Card>
  );
  const wrap =
    "block h-full w-full rounded-xl text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 [&>[data-slot=card]]:h-full [&>[data-slot=card]]:transition-colors hover:[&>[data-slot=card]]:bg-muted/60";
  if (onClick && href) {
    return (
      <>
        <Link
          href={href}
          onClick={(e) => {
            if (active) return; // đang chọn: mở danh sách như link thường
            e.preventDefault();
            onClick();
          }}
          // Tên đọc giữ cố định; trạng thái chọn báo bằng aria-current, thao tác của lần bấm tới đọc qua aria-describedby
          // (đổi theo trạng thái) và title cho người dùng chuột. KpiRow thông báo thêm khi đổi thẻ (aria-live).
          aria-current={active || undefined}
          aria-label={label}
          aria-describedby={hintId}
          title={active ? "Bấm để xem danh sách" : "Bấm để chọn thẻ này"}
          className={cn(wrap, active && "hover:[&>[data-slot=card]]:bg-active")}
        >
          {card}
        </Link>
        {/* `hidden`: không nằm trong luồng đọc tuần tự / không bị đọc hai lần, nhưng aria-describedby vẫn lấy được
            nội dung (mô tả được tính cả từ phần tử ẩn); không chiếm ô lưới. */}
        <span id={hintId} hidden>
          {active ? "Đang chọn. Bấm để xem danh sách đã lọc." : "Bấm để chọn thẻ này."}
        </span>
      </>
    );
  }
  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        aria-pressed={pressed}
        aria-label={`${label}: lọc theo mục này`}
        className={cn(wrap, pressed && "[&>[data-slot=card]]:ring-2 [&>[data-slot=card]]:ring-primary/40")}
      >
        {card}
      </button>
    );
  }
  if (!href) return card;
  return (
    <Link
      href={href}
      aria-label={`${label}: xem danh sách`}
      className="block h-full rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50 [&>[data-slot=card]]:h-full [&>[data-slot=card]]:transition-colors hover:[&>[data-slot=card]]:bg-muted/60"
    >
      {card}
    </Link>
  );
}
