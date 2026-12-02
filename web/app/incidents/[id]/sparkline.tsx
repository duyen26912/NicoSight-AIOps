// Sparkline SVG nhỏ cho tab Tổng quan (G5-22): chuỗi điểm + đường nền (đứt) + vạch alert_time. Không thư viện chart:
// chỉ cần hình dáng, con số nằm ở chữ bên cạnh.
import { cn } from "@/lib/utils";

const W = 160;
const H = 36;

export function Sparkline({
  points,
  baseline,
  alertTime,
  bad,
  label,
  className,
}: {
  points: [string, number][];
  baseline: number | null;
  alertTime: string;
  bad: boolean;
  label: string;
  className?: string;
}) {
  const xs = points.map(([t]) => Date.parse(t));
  const ys = points.map(([, v]) => v);
  if (points.length < 2) {
    return <div className={cn("flex h-9 items-center text-xs text-muted-foreground", className)}>Không đủ điểm để vẽ</div>;
  }
  const x0 = xs[0];
  const x1 = xs[xs.length - 1];
  const yMax = Math.max(...ys, baseline ?? 0) * 1.1 || 1;
  const x = (t: number) => ((t - x0) / (x1 - x0 || 1)) * W;
  const y = (v: number) => H - (v / yMax) * H;
  const d = points.map(([, v], i) => `${i ? "L" : "M"}${x(xs[i]).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const at = Date.parse(alertTime);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className={cn("h-9 w-full", className)} role="img" aria-label={label}>
      {at >= x0 && at <= x1 ? (
        <line x1={x(at)} x2={x(at)} y1={0} y2={H} className="stroke-muted-foreground/40" strokeWidth={1} strokeDasharray="2 2" />
      ) : null}
      {baseline !== null ? (
        <line x1={0} x2={W} y1={y(baseline)} y2={y(baseline)} className="stroke-muted-foreground" strokeWidth={1} strokeDasharray="4 3" />
      ) : null}
      <path d={d} fill="none" className={bad ? "stroke-critical" : "stroke-primary"} strokeWidth={1.6} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
