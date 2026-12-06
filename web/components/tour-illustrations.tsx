// Hình minh hoạ trong card tour (G5-39): khung cửa sổ trình duyệt thu nhỏ + bố cục đơn giản của từng màn,
// vẽ bằng JSX với token màu (bg-primary, bg-muted, ...) nên đổi theo bảng màu xanh / đen / cam và chế độ tối.
import type { ReactNode } from "react";

import type { TourArt } from "@/lib/tour";
import { cn } from "@/lib/utils";

const bar = "block h-1.5 rounded-full";
const line = cn(bar, "bg-muted-foreground/30");
const strong = cn(bar, "bg-foreground/55");
const accent = cn(bar, "bg-primary");
const soft = cn(bar, "bg-primary/25");

/** Khung cửa sổ: ba chấm + thanh địa chỉ, nội dung bên trong. */
function Window({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-hidden rounded-lg border border-border bg-card shadow-sm", className)}>
      <div className="flex items-center gap-1 border-b border-border bg-muted/60 px-2 py-1.5">
        <span className="size-1.5 rounded-full bg-muted-foreground/40" />
        <span className="size-1.5 rounded-full bg-muted-foreground/40" />
        <span className="size-1.5 rounded-full bg-muted-foreground/40" />
        <span className="ml-1.5 h-2 w-1/2 rounded-full bg-muted-foreground/15" />
      </div>
      <div className="space-y-2 p-3">{children}</div>
    </div>
  );
}

function Dashboard() {
  return (
    <Window>
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-1.5", i === 1 && "border-primary/40 bg-primary/5")}>
            <span className={cn(line, "w-1/2")} />
            <span className={cn(i === 1 ? accent : strong, "h-2.5 w-2/3")} />
          </div>
        ))}
      </div>
      <div className="flex h-14 items-end gap-1 rounded-md border border-border p-2">
        {[40, 65, 35, 80, 55, 90, 60, 45].map((h, i) => (
          <span key={i} className={cn("w-full rounded-sm", i === 5 ? "bg-primary" : "bg-primary/25")} style={{ height: `${h}%` }} />
        ))}
      </div>
    </Window>
  );
}

function Incidents() {
  const dots = ["bg-critical", "bg-warning", "bg-success", "bg-warning"];
  return (
    <Window>
      <div className="flex gap-1.5">
        <span className={cn(accent, "h-4 w-12 rounded-md")} />
        <span className={cn(line, "h-4 w-12 rounded-md")} />
        <span className={cn(line, "h-4 w-12 rounded-md")} />
      </div>
      <div className="space-y-1.5">
        {dots.map((d, i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md border border-border px-2 py-1.5", i === 0 && "border-primary/40 bg-primary/5")}>
            <span className={cn("size-2 rounded-full", d)} />
            <span className={cn(strong, "w-1/4")} />
            <span className={cn(line, "w-1/3")} />
            <span className={cn(soft, "ml-auto w-8")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function Approvals() {
  return (
    <Window>
      {[0, 1].map((i) => (
        <div key={i} className={cn("space-y-2 rounded-md border border-border p-2", i === 0 && "border-primary/40 bg-primary/5")}>
          <div className="flex items-center gap-2">
            <span className="size-2 rounded-full bg-warning" />
            <span className={cn(strong, "w-1/3")} />
            <span className={cn(line, "w-1/4")} />
          </div>
          <div className="flex gap-1.5">
            <span className="flex h-4 w-14 items-center justify-center rounded-md bg-primary" />
            <span className="h-4 w-14 rounded-md border border-border" />
          </div>
        </div>
      ))}
    </Window>
  );
}

function Agent() {
  return (
    <Window>
      <div className="space-y-2">
        <div className="ml-auto w-3/5 space-y-1 rounded-lg rounded-br-sm bg-primary p-2">
          <span className={cn(bar, "w-full bg-primary-foreground/70")} />
          <span className={cn(bar, "w-2/3 bg-primary-foreground/70")} />
        </div>
        <div className="w-4/5 space-y-1 rounded-lg rounded-bl-sm border border-border bg-muted/50 p-2">
          <span className={cn(line, "w-full")} />
          <span className={cn(line, "w-5/6")} />
          <span className={cn(line, "w-1/2")} />
        </div>
      </div>
      <div className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
        <span className={cn(line, "w-1/2")} />
        <span className="ml-auto size-3.5 rounded-full bg-primary" />
      </div>
    </Window>
  );
}

function Memory() {
  return (
    <Window>
      <div className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
        <span className="size-2.5 rounded-full border-2 border-muted-foreground/40" />
        <span className={cn(line, "w-1/3")} />
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-2", i === 0 && "border-primary/40 bg-primary/5")}>
            <span className={cn(i === 0 ? accent : strong, "w-2/3")} />
            <span className={cn(line, "w-full")} />
            <span className={cn(line, "w-4/5")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function Audit() {
  return (
    <Window>
      <div className="space-y-1.5">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md border border-border px-2 py-1.5", i === 1 && "border-primary/40 bg-primary/5")}>
            <span className={cn(line, "w-8")} />
            <span className={cn(strong, "w-1/4")} />
            <span className={cn(line, "w-1/3")} />
            <span className={cn(i === 1 ? accent : soft, "ml-auto w-6")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

/** Lời chào: cụm máy chủ, cửa sổ dashboard có biểu đồ, thẻ cảnh báo và chip AI (phẳng, vẽ bằng token màu). */
function Welcome() {
  const card = "fill-card stroke-border";
  return (
    <svg viewBox="0 0 480 176" role="presentation" className="mx-auto h-auto w-full max-w-md">
      <ellipse cx={240} cy={152} rx={170} ry={14} className="fill-primary/10" />
      <ellipse cx={240} cy={152} rx={120} ry={9} className="fill-primary/10" />
      {/* đám mây */}
      <g className="fill-primary/25">
        <circle cx={78} cy={64} r={16} />
        <circle cx={100} cy={54} r={21} />
        <circle cx={124} cy={66} r={15} />
        <rect x={62} y={64} width={78} height={17} rx={8.5} />
      </g>
      {/* cụm máy chủ */}
      {[22, 50, 78].map((y) => (
        <g key={y}>
          <rect x={300} y={y} width={96} height={24} rx={7} strokeWidth={1.5} className={card} />
          <circle cx={376} cy={y + 12} r={3} className="fill-success" />
          <circle cx={365} cy={y + 12} r={3} className="fill-primary" />
          <rect x={311} y={y + 9} width={34} height={6} rx={3} className="fill-muted-foreground/30" />
        </g>
      ))}
      {/* cửa sổ dashboard */}
      <rect x={134} y={44} width={214} height={96} rx={12} strokeWidth={1.5} className={card} />
      <path d="M134 56 a12 12 0 0 1 12 -12 h190 a12 12 0 0 1 12 12 v10 h-214 z" className="fill-muted/70" />
      <circle cx={148} cy={55} r={2.5} className="fill-muted-foreground/40" />
      <circle cx={158} cy={55} r={2.5} className="fill-muted-foreground/40" />
      <circle cx={168} cy={55} r={2.5} className="fill-muted-foreground/40" />
      <g className="fill-primary/30">
        <rect x={148} y={78} width={36} height={6} rx={3} />
        <rect x={148} y={91} width={28} height={6} rx={3} />
        <rect x={148} y={104} width={32} height={6} rx={3} />
      </g>
      <polyline points="200,112 224,92 244,102 270,80 296,90 330,70" fill="none" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" className="stroke-primary" />
      <g className="fill-primary/25">
        <rect x={290} y={112} width={8} height={14} rx={2} />
        <rect x={304} y={104} width={8} height={22} rx={2} />
        <rect x={318} y={96} width={8} height={30} rx={2} />
      </g>
      {/* thẻ cảnh báo */}
      <g style={{ filter: "drop-shadow(0 4px 8px rgb(0 0 0 / 0.12))" }}>
        <rect x={100} y={108} width={132} height={40} rx={10} strokeWidth={1.5} className={card} />
      </g>
      <path d="M124 119 l11 19 h-22 z" strokeWidth={3} strokeLinejoin="round" className="fill-critical stroke-critical" />
      <rect x={122.5} y={125} width={3} height={6} rx={1.5} className="fill-card" />
      <circle cx={124} cy={134.5} r={1.6} className="fill-card" />
      <rect x={146} y={120} width={70} height={7} rx={3.5} className="fill-foreground/55" />
      <rect x={146} y={133} width={48} height={6} rx={3} className="fill-muted-foreground/30" />
      {/* chip AI */}
      <g style={{ filter: "drop-shadow(0 4px 8px rgb(0 0 0 / 0.12))" }}>
        <rect x={336} y={80} width={54} height={54} rx={14} strokeWidth={1.5} className="fill-card stroke-primary/40" />
      </g>
      <g strokeWidth={2} strokeLinecap="round" className="stroke-primary">
        {[348, 363, 378].map((x) => (
          <g key={x}>
            <path d={`M${x} 80 v-5`} />
            <path d={`M${x} 134 v5`} />
          </g>
        ))}
      </g>
      <text x={363} y={113} textAnchor="middle" fontSize={20} fontWeight={800} className="fill-primary font-sans">
        AI
      </text>
    </svg>
  );
}

const ART: Record<TourArt, () => ReactNode> = {
  welcome: Welcome,
  dashboard: Dashboard,
  incidents: Incidents,
  approvals: Approvals,
  agent: Agent,
  memory: Memory,
  audit: Audit,
};

export function TourArtwork({ art, className }: { art: TourArt; className?: string }) {
  const Art = ART[art];
  return (
    <div aria-hidden className={cn("rounded-xl bg-muted/50 p-3", className)}>
      <Art />
    </div>
  );
}
