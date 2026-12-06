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

/** Lời chào: sơ đồ nhánh từ một cảnh báo qua chẩn đoán, đề xuất, phê duyệt tới mốc khắc phục (cùng ngôn ngữ hình với các bước sau). */
function Welcome() {
  const pill = (y: number, label: string, tone: "success" | "primary" | "warning") => {
    const cls = {
      success: "fill-success/10 stroke-success/40 [&+text]:fill-success",
      primary: "fill-primary stroke-primary [&+text]:fill-primary-foreground",
      warning: "fill-warning/10 stroke-warning/40 [&+text]:fill-warning",
    }[tone];
    return (
      <g key={label}>
        <rect x={236} y={y - 17} width={112} height={34} rx={17} strokeWidth={1.5} className={cls} />
        <text x={292} y={y + 4.5} textAnchor="middle" fontSize={13} fontWeight={600} className="font-sans">
          {label}
        </text>
      </g>
    );
  };
  return (
    <svg viewBox="0 0 520 200" role="presentation" className="mx-auto h-auto w-full max-w-lg">
      {/* nhánh */}
      <g fill="none" strokeWidth={2} strokeLinecap="round" className="stroke-primary/35">
        <path d="M146 100 C 196 100 186 44 236 44" />
        <path d="M146 100 C 196 100 186 156 236 156" />
      </g>
      <path d="M146 100 H 236" strokeWidth={2.5} strokeLinecap="round" className="stroke-primary" />
      <path d="M348 100 H 438" strokeWidth={2.5} strokeLinecap="round" className="stroke-primary" />
      {/* thẻ cảnh báo */}
      <rect x={22} y={52} width={124} height={96} rx={14} strokeWidth={1.5} className="fill-card stroke-border" />
      <circle cx={48} cy={80} r={11} className="fill-critical" />
      <rect x={68} y={72} width={60} height={7} rx={3.5} className="fill-foreground/55" />
      <rect x={68} y={85} width={38} height={6} rx={3} className="fill-muted-foreground/25" />
      <rect x={36} y={106} width={94} height={7} rx={3.5} className="fill-muted-foreground/30" />
      <rect x={36} y={121} width={70} height={7} rx={3.5} className="fill-muted-foreground/30" />
      <text x={84} y={172} textAnchor="middle" fontSize={12} fontWeight={500} className="fill-muted-foreground font-sans">
        Cảnh báo
      </text>
      {/* ba bước */}
      {pill(44, "Chẩn đoán", "success")}
      {pill(100, "Đề xuất", "primary")}
      {pill(156, "Phê duyệt", "warning")}
      {/* mốc khắc phục */}
      <path d="M452 84 V50" strokeWidth={2.5} strokeLinecap="round" className="stroke-muted-foreground/60" />
      <path d="M452 50 L486 60 L452 72 Z" className="fill-primary" />
      <circle cx={452} cy={100} r={16} className="fill-primary/20" />
      <circle cx={452} cy={100} r={8} className="fill-primary" />
      <text x={452} y={140} textAnchor="middle" fontSize={12} fontWeight={500} className="fill-muted-foreground font-sans">
        Khắc phục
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
