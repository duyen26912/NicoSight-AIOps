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

/** Lời chào: từ cảnh báo đi qua agent tới đề xuất được duyệt (cùng ngôn ngữ hình với sơ đồ mẫu: thẻ, nhánh, mốc). */
function Welcome() {
  const node = "flex h-7 items-center rounded-full border px-3 text-xs font-semibold";
  return (
    <div className="flex items-center justify-center gap-0 px-2 py-8" aria-hidden>
      <div className="flex w-28 flex-col gap-1.5 rounded-xl border border-border bg-card p-2.5 shadow-sm">
        <div className="flex items-center gap-1.5">
          <span className="size-3.5 rounded-full bg-critical" />
          <span className={cn(strong, "w-3/5")} />
        </div>
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-4/5")} />
      </div>
      <span className="h-0.5 w-6 bg-primary/40" />
      <div className="flex flex-col gap-2">
        <span className={cn(node, "border-success/30 bg-success/10 text-success")}>Chẩn đoán</span>
        <span className={cn(node, "border-primary bg-primary text-primary-foreground")}>Đề xuất</span>
        <span className={cn(node, "border-warning/30 bg-warning/10 text-warning")}>Phê duyệt</span>
      </div>
      <span className="h-0.5 w-6 bg-primary/40" />
      <div className="flex flex-col items-center gap-1">
        <span className="flex size-6 items-center justify-center rounded-full bg-primary/20">
          <span className="size-3 rounded-full bg-primary" />
        </span>
        <span className="text-[11px] font-medium text-muted-foreground">Khắc phục</span>
      </div>
    </div>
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
