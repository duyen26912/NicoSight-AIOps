// Sparkline SVG nhỏ cho tab Tổng quan (G5-22): chuỗi điểm + đường nền (đứt) + vạch alert_time. Không thư viện chart.
// G6-17: trục y luôn từ 0 (không tự co trục), dải nền ±1,5 × (ngưỡng "về mức nền"), nhãn thấp nhất / cao nhất, mốc giờ
// đầu – cuối, rê chuột từng điểm ra giá trị + giờ (`<title>`). `calm` (lưu lượng): trục tối thiểu 2 × nền để nhiễu quanh
// nền không trông như dao động lớn.
import { dateTimeTitle, formatClock } from "@/components/incident-display";
import { cn } from "@/lib/utils";

import { BACK_FACTOR } from "./readable";

const W = 160;
const H = 36;

const hhmm = (ms: number) => formatClock(new Date(ms)).slice(0, 5);

export function Sparkline({
  points,
  baseline,
  alertTime,
  bad,
  label,
  format,
  calm = false,
  className,
}: {
  points: [string, number][];
  baseline: number | null;
  alertTime: string;
  bad: boolean;
  label: string;
  /** Định dạng giá trị (đơn vị) cho nhãn và tooltip. */
  format: (v: number) => string;
  calm?: boolean;
  className?: string;
}) {
  const xs = points.map(([t]) => Date.parse(t));
  const ys = points.map(([, v]) => v);
  if (points.length < 2) {
    return <div className={cn("flex h-9 items-center text-xs text-muted-foreground", className)}>Không đủ điểm để vẽ</div>;
  }
  const x0 = xs[0];
  const x1 = xs[xs.length - 1];
  const vMin = Math.min(...ys);
  const vMax = Math.max(...ys);
  const band = baseline !== null && baseline > 0 ? ([baseline / BACK_FACTOR, baseline * BACK_FACTOR] as const) : null;
  const top = Math.max(vMax, band?.[1] ?? 0, calm && baseline ? baseline * 2 : 0) * 1.1 || 1;
  const x = (t: number) => ((t - x0) / (x1 - x0 || 1)) * W;
  const y = (v: number) => H - (v / top) * H;
  const d = points.map(([, v], i) => `${i ? "L" : "M"}${x(xs[i]).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const at = Date.parse(alertTime);
  const step = W / points.length;
  return (
    <div className={className}>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-9 w-full" role="img" aria-label={label}>
        {band ? (
          <rect x={0} width={W} y={y(band[1])} height={Math.max(0.5, y(band[0]) - y(band[1]))} className="fill-muted-foreground/10">
            <title>{`Dải nền: ${format(band[0])} – ${format(band[1])} (nền ${format(baseline!)} ÷/× ${BACK_FACTOR})`}</title>
          </rect>
        ) : null}
        {at >= x0 && at <= x1 ? (
          <line x1={x(at)} x2={x(at)} y1={0} y2={H} className="stroke-muted-foreground/40" strokeWidth={1} strokeDasharray="2 2" />
        ) : null}
        {baseline !== null ? (
          <line x1={0} x2={W} y1={y(baseline)} y2={y(baseline)} className="stroke-muted-foreground" strokeWidth={1} strokeDasharray="4 3" />
        ) : null}
        <path d={d} fill="none" className={bad ? "stroke-critical" : "stroke-primary"} strokeWidth={1.6} vectorEffect="non-scaling-stroke" />
        {/* Vùng rê chuột: mỗi điểm một cột trong suốt, tooltip giá trị + giờ. */}
        {points.map(([t, v], i) => (
          <rect key={t} x={Math.max(0, x(xs[i]) - step / 2)} width={step} y={0} height={H} fill="transparent">
            <title>{`${hhmm(xs[i])}: ${format(v)}`}</title>
          </rect>
        ))}
      </svg>
      <div className="mt-0.5 flex items-baseline justify-between gap-2 text-[11px] text-muted-foreground tabular-nums">
        <time dateTime={points[0][0]} title={dateTimeTitle(points[0][0])}>
          {hhmm(x0)}
        </time>
        <span className="truncate">
          thấp nhất {format(vMin)} · cao nhất {format(vMax)}
        </span>
        <time dateTime={points[points.length - 1][0]} title={dateTimeTitle(points[points.length - 1][0])}>
          {hhmm(x1)}
        </time>
      </div>
    </div>
  );
}
