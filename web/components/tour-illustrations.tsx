// Hình minh hoạ trong card tour (G5-39 + mở rộng toàn app và các trang chi tiết): khung cửa sổ trình duyệt thu nhỏ +
// bố cục đơn giản của từng màn/khu vực, vẽ bằng JSX với token màu (bg-primary, bg-muted, ...) nên đổi theo bảng màu
// xanh / đen / cam và chế độ tối.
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

// ---- Hình các mục sidebar ----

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

function FinOps() {
  return (
    <Window>
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-1.5", i === 0 && "border-primary/40 bg-primary/5")}>
            <span className={cn(line, "w-1/2")} />
            <span className={cn(i === 0 ? accent : strong, "h-2 w-3/4")} />
          </div>
        ))}
      </div>
      <div className="relative flex h-14 items-end gap-1.5 rounded-md border border-border px-2 pt-3 pb-1.5">
        <span className="pointer-events-none absolute inset-x-2 top-4 border-t border-dashed border-warning" />
        {[35, 25, 50, 40, 82, 55, 68].map((h, i) => (
          <span key={i} className={cn("w-full rounded-sm", i === 4 ? "bg-warning" : "bg-primary/35")} style={{ height: `${h}%` }} />
        ))}
      </div>
    </Window>
  );
}

function Chaos() {
  return (
    <Window>
      <div className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5">
        <span className="size-2 rounded-full bg-warning" />
        <span className={cn(strong, "w-1/3")} />
        <span className="ml-auto h-3.5 w-12 rounded-md bg-primary" />
      </div>
      <div className="space-y-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <span className={cn("size-2 rounded-full", i === 0 ? "bg-success" : "bg-muted-foreground/40")} />
            <span className={cn(strong, "w-1/4")} />
            <span className={cn(line, "w-1/3")} />
            <span className={cn(soft, "ml-auto w-7")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function Evaluation() {
  return (
    <Window>
      <div className="space-y-1.5 rounded-md border border-border p-2">
        {[88, 54, 41, 30].map((w, i) => (
          <div key={i} className="flex items-center gap-2">
            <span className={cn(i === 0 ? strong : line, "w-8 shrink-0")} />
            <span className={cn(bar, "h-2", i === 0 ? "bg-primary" : "bg-primary/30")} style={{ width: `${w}%` }} />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        {[0, 1].map((i) => (
          <div key={i} className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <span className={cn("size-2 rounded-full", i === 0 ? "bg-success" : "bg-primary/60")} />
            <span className={cn(strong, "w-1/2")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function Settings() {
  return (
    <Window>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5">
          <span className={cn(strong, "w-1/3")} />
          <div className="flex gap-1">
            <span className="size-3 rounded-full bg-primary" />
            <span className="size-3 rounded-full bg-foreground/60" />
            <span className="size-3 rounded-full bg-warning" />
          </div>
        </div>
        {[0, 1].map((i) => (
          <div key={i} className="flex items-center justify-between rounded-md border border-border px-2 py-1.5">
            <span className={cn(line, "w-2/5")} />
            <span className="flex h-3.5 w-7 items-center rounded-full bg-primary/25 p-0.5">
              <span className={cn("size-2.5 rounded-full", i === 0 ? "ml-auto bg-primary" : "bg-muted-foreground/50")} />
            </span>
          </div>
        ))}
      </div>
    </Window>
  );
}

// ---- Hình chi tiết trang Incident Detail ----

function IncidentCommander() {
  return (
    <Window>
      <div className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 p-2">
        <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary/20">
          <span className="size-2.5 rounded-full bg-primary" />
        </span>
        <div className="flex-1 space-y-1">
          <span className={cn(strong, "w-1/2")} />
          <span className={cn(line, "w-1/3")} />
        </div>
        <span className="h-5 w-16 rounded-md bg-primary" />
      </div>
      <div className="flex items-center gap-1.5">
        <span className="h-3.5 w-10 rounded-full bg-critical/25" />
        <span className="h-3.5 w-14 rounded-full bg-warning/25" />
        <span className={cn(line, "ml-auto w-1/3")} />
      </div>
    </Window>
  );
}

function IncidentViews() {
  return (
    <Window>
      <div className="flex w-fit gap-1 rounded-md bg-muted p-1">
        <span className="h-4 w-16 rounded-sm bg-primary" />
        <span className="h-4 w-20 rounded-sm bg-card" />
      </div>
      <div className="grid grid-cols-4 gap-1">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className={cn("h-3.5 rounded-sm", i === 0 ? "bg-primary/25" : "bg-muted")} />
        ))}
      </div>
      <div className="space-y-1.5 rounded-md border border-border p-2">
        <span className={cn(strong, "w-1/2")} />
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-3/4")} />
      </div>
    </Window>
  );
}

function IncidentProgress() {
  const states = ["bg-primary", "bg-primary", "bg-warning", "bg-muted-foreground/30"];
  return (
    <Window>
      <div className="space-y-2">
        {states.map((dot, i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md px-1.5 py-1", i === 2 && "bg-primary/8 ring-1 ring-primary/30")}>
            <span className={cn("size-2.5 shrink-0 rounded-full", dot)} />
            <span className={cn(i <= 2 ? strong : line, "w-2/5")} />
            <span className={cn(line, "ml-auto w-8")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function IncidentStage() {
  return (
    <Window>
      <div className="space-y-1.5 rounded-md border border-primary/40 bg-primary/5 p-2">
        <span className={cn(accent, "w-1/3")} />
        <span className={cn(line, "w-5/6")} />
        <div className="flex gap-1 pt-0.5">
          <span className="h-1.5 flex-1 rounded-full bg-primary" />
          <span className="h-1.5 flex-1 rounded-full bg-primary" />
          <span className="h-1.5 flex-1 rounded-full bg-primary" />
        </div>
      </div>
      <div className="flex gap-1.5">
        <span className="h-5 flex-1 rounded-md bg-primary" />
        <span className="h-5 flex-1 rounded-md border border-border" />
      </div>
    </Window>
  );
}

// ---- Hình chế độ Chi tiết kỹ thuật của incident ----

/** Hàng tab dạng viên, tab thứ `active` được tô. */
function TabRow({ active, count = 5 }: { active: number; count?: number }) {
  return (
    <div className="flex gap-1 rounded-md bg-muted p-1">
      {Array.from({ length: count }, (_, i) => (
        <span key={i} className={cn("h-3 flex-1 rounded-sm", i === active ? "bg-primary" : "bg-card")} />
      ))}
    </div>
  );
}

function TechTabs() {
  return (
    <Window>
      <div className="space-y-1 rounded-md bg-muted p-1 ring-1 ring-primary/30">
        {[0, 1].map((row) => (
          <div key={row} className="flex gap-1">
            {[0, 1, 2, 3, 4].map((i) => (
              <span key={i} className={cn("h-3 flex-1 rounded-sm", row === 0 && i === 0 ? "bg-primary" : "bg-card")} />
            ))}
          </div>
        ))}
      </div>
      <div className="space-y-1.5 rounded-md border border-border p-2">
        <span className={cn(strong, "w-1/3")} />
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-2/3")} />
      </div>
    </Window>
  );
}

function TechOverview() {
  return (
    <Window>
      <TabRow active={0} />
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="space-y-1.5 rounded-md border border-border p-1.5">
            <span className={cn(line, "w-2/3")} />
            <span className={cn(i === 1 ? "bg-critical/60" : "bg-foreground/55", bar, "w-1/2")} />
            <svg viewBox="0 0 40 12" className="h-3 w-full" role="presentation">
              <polyline
                points={i === 1 ? "0,10 14,10 18,2 24,2 26,10 40,10" : "0,7 6,5 12,8 18,4 24,7 30,5 40,6"}
                fill="none"
                strokeWidth={1.5}
                className="stroke-primary"
              />
            </svg>
          </div>
        ))}
      </div>
    </Window>
  );
}

function TechProposals() {
  return (
    <Window>
      <TabRow active={1} />
      <div className="space-y-1.5 rounded-md border border-primary/40 bg-primary/5 p-2">
        <span className="block h-2 w-2/3 rounded-sm bg-foreground/15" />
        <div className="flex gap-1">
          <span className="h-3.5 w-12 rounded-full bg-success/25" />
          <span className="h-3.5 w-10 rounded-full bg-warning/25" />
        </div>
        <div className="flex gap-1.5 pt-0.5">
          <span className="h-4 w-14 rounded-md bg-primary" />
          <span className="h-4 w-14 rounded-md border border-border bg-card" />
        </div>
      </div>
    </Window>
  );
}

function TechSuspects() {
  const widths = ["w-full", "w-4/5", "w-3/5", "w-2/5", "w-1/4"];
  return (
    <Window>
      <TabRow active={2} />
      <div className="space-y-1.5">
        {widths.map((w, i) => (
          <div key={w} className="flex items-center gap-2">
            <span className="w-3 font-mono text-[8px] leading-none text-muted-foreground">{i + 1}</span>
            <span className={cn(bar, "h-2", w, i === 1 ? "bg-primary" : "bg-muted-foreground/30")} />
            <span className={cn("ml-auto h-2.5 w-8 shrink-0 rounded-full", i === 1 ? "bg-primary/25" : "bg-muted")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function TechAnalysis() {
  return (
    <Window>
      <TabRow active={3} />
      <div className="space-y-1.5 rounded-md border border-primary/40 bg-primary/5 p-2">
        <span className={cn(accent, "w-1/3")} />
        <span className={cn(strong, "w-5/6")} />
      </div>
      <div className="flex items-center gap-1">
        <span className="size-4 rounded-full bg-critical/60" />
        <span className="h-0.5 flex-1 bg-muted-foreground/40" />
        <span className="size-4 rounded-full bg-warning/50" />
        <span className="h-0.5 flex-1 bg-muted-foreground/40" />
        <span className="size-4 rounded-full bg-muted-foreground/30" />
      </div>
    </Window>
  );
}

function TechTrace() {
  return (
    <Window>
      <TabRow active={4} />
      <div className="space-y-1.5 border-l-2 border-primary/30 pl-2">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("flex items-center gap-1.5 rounded-sm px-1 py-0.5", i === 2 && "bg-primary/8 ring-1 ring-primary/30")}>
            <span className={cn("size-2 shrink-0 rounded-full", i < 3 ? "bg-primary" : "bg-muted-foreground/30")} />
            <span className={cn(i < 3 ? strong : line, i === 2 ? "w-1/2" : "w-1/3")} />
            <span className={cn("ml-auto h-2.5 w-6 rounded-sm", i === 2 ? "bg-primary/25" : "bg-muted")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function TechAlerts() {
  return (
    <Window>
      <TabRow active={0} />
      <div className="overflow-hidden rounded-md border border-border">
        <div className="flex gap-2 bg-muted px-2 py-1">
          <span className={cn(line, "w-1/4")} />
          <span className={cn(line, "ml-auto w-1/6")} />
        </div>
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-2 border-t border-border px-2 py-1">
            <span className={cn("size-2 shrink-0 rounded-full", i === 0 ? "bg-critical" : "bg-warning")} />
            <span className={cn(strong, "w-2/5")} />
            <span className={cn(soft, "ml-auto w-8")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function TechEvidence() {
  return (
    <Window>
      <TabRow active={1} />
      <div className="grid grid-cols-2 gap-1.5">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("space-y-1 rounded-md border border-border p-1.5", i === 0 && "border-primary/40 bg-primary/5")}>
            <div className="flex items-center gap-1">
              <span className="h-2.5 w-6 rounded-sm bg-foreground/15" />
              <span className={cn(line, "w-1/3")} />
            </div>
            <span className={cn(strong, "w-5/6")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function TechSources() {
  return (
    <Window>
      <TabRow active={2} />
      {[0, 1].map((i) => (
        <div key={i} className="flex items-center gap-2 rounded-md border border-border p-1.5">
          <span className={cn("flex h-5 w-4 shrink-0 rounded-sm", i === 0 ? "bg-primary/25" : "bg-muted")} />
          <div className="flex-1 space-y-1">
            <span className={cn(strong, "w-1/2")} />
            <span className={cn(line, "w-4/5")} />
          </div>
        </div>
      ))}
    </Window>
  );
}

function TechTimeline() {
  return (
    <Window>
      <TabRow active={3} />
      <div className="space-y-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-2">
            <span className={cn(line, "w-6 shrink-0")} />
            <span className={cn("size-2 shrink-0 rounded-full", i === 2 ? "bg-success" : "bg-primary")} />
            <span className={cn(strong, i === 1 ? "w-1/3" : "w-1/2")} />
          </div>
        ))}
      </div>
      <div className="flex items-center gap-1.5 border-t border-border pt-1.5">
        <span className="size-3 rounded-full bg-primary/25" />
        <span className={cn(line, "w-2/5")} />
      </div>
    </Window>
  );
}

function TechPostmortem() {
  return (
    <Window>
      <TabRow active={4} />
      <div className="space-y-1.5 rounded-md border border-border p-2">
        <div className="flex items-center gap-1.5">
          <span className={cn(strong, "w-1/3")} />
          <span className="ml-auto h-3 w-10 rounded-full bg-success/25" />
        </div>
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-5/6")} />
        <span className={cn(line, "w-2/3")} />
      </div>
      <div className="flex justify-end gap-1.5">
        <span className="h-4 w-12 rounded-md border border-border" />
        <span className="h-4 w-12 rounded-md bg-primary" />
      </div>
    </Window>
  );
}

// ---- Hình chi tiết trang FinOps ----

function FinOpsRange() {
  return (
    <Window>
      <div className="flex items-center justify-between gap-2">
        <div className="space-y-1">
          <span className={cn(strong, "w-20")} />
          <span className={cn(line, "w-14")} />
        </div>
        <div className="flex gap-1.5">
          <span className="h-5 w-16 rounded-md border border-primary/50 bg-primary/10" />
          <span className="h-5 w-10 rounded-md border border-border" />
        </div>
      </div>
      <div className="flex gap-1.5 pt-1">
        {["7d", "14d", "30d"].map((k, i) => (
          <span
            key={k}
            className={cn("flex h-5 flex-1 items-center justify-center rounded-md border text-[10px] font-mono", i === 0 ? "border-primary/40 bg-primary/10 text-primary" : "border-border text-muted-foreground")}
          >
            {k}
          </span>
        ))}
      </div>
    </Window>
  );
}

function FinOpsKpi() {
  return (
    <Window>
      <div className="grid grid-cols-2 gap-1.5">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-2", i < 2 && "border-primary/35 bg-primary/5")}>
            <span className={cn(line, "w-1/2")} />
            <span className={cn(i === 0 ? accent : strong, "h-2.5 w-2/3")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function FinOpsDaily() {
  return (
    <Window>
      <div className="flex items-center justify-between">
        <span className={cn(strong, "w-1/3")} />
        <span className="h-2.5 w-12 rounded-full bg-warning/30" />
      </div>
      <div className="relative flex h-16 items-end gap-1.5 rounded-md border border-border px-2 pt-4 pb-1.5">
        <span className="pointer-events-none absolute inset-x-2 top-5 border-t border-dashed border-warning" />
        {[42, 18, 56, 22, 30, 48, 86].map((h, i) => (
          <span key={i} className={cn("w-full rounded-sm", i === 6 ? "bg-primary" : "bg-primary/30")} style={{ height: `${h}%` }} />
        ))}
      </div>
    </Window>
  );
}

function FinOpsBreakdown() {
  const widths = ["78%", "52%", "24%"];
  return (
    <Window>
      <div className="space-y-2">
        {widths.map((w, i) => (
          <div key={i} className="space-y-1">
            <div className="flex justify-between">
              <span className={cn(i === 0 ? strong : line, "w-1/3")} />
              <span className={cn(line, "w-10")} />
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-muted">
              <div className={cn("h-full rounded-full", i === 0 ? "bg-primary" : "bg-primary/45")} style={{ width: w }} />
            </div>
          </div>
        ))}
      </div>
    </Window>
  );
}

function FinOpsTables() {
  return (
    <Window>
      <div className="space-y-1.5">
        <div className="flex gap-2 border-b border-border pb-1">
          <span className={cn(line, "w-1/3")} />
          <span className={cn(line, "ml-auto w-8")} />
          <span className={cn(line, "w-8")} />
        </div>
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md px-1.5 py-1", i === 0 && "bg-primary/5")}>
            <span className={cn(i === 0 ? accent : strong, "w-1/3")} />
            <span className={cn(line, "ml-auto w-8")} />
            <span className={cn(soft, "w-8")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

// ---- Hình chi tiết trang Chaos ----

function ChaosStatus() {
  return (
    <Window>
      <div className="grid grid-cols-2 gap-1.5">
        {[
          { tone: "border-warning/40 bg-warning/5", barCls: "bg-warning" },
          { tone: "border-border", barCls: "bg-foreground/55" },
          { tone: "border-success/40 bg-success/5", barCls: "bg-success" },
          { tone: "border-border", barCls: "bg-primary" },
        ].map((item, i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border p-2", item.tone)}>
            <span className={cn(line, "w-1/2")} />
            <span className={cn(bar, item.barCls, "h-2.5 w-2/3")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function ChaosFilters() {
  return (
    <Window>
      <div className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5">
        <span className="size-2.5 rounded-full border-2 border-primary" />
        <span className={cn(line, "w-1/2")} />
        <span className="ml-auto rounded border border-border px-1 font-mono text-[9px] text-muted-foreground">/</span>
      </div>
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center justify-between rounded-md border border-border px-2 py-1.5">
            <span className={cn(line, "w-2/3")} />
            <span className="size-1.5 rounded-full bg-muted-foreground/40" />
          </div>
        ))}
      </div>
    </Window>
  );
}

function ChaosTable() {
  return (
    <Window>
      <div className="space-y-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md border border-border px-2 py-1.5", i === 0 && "border-primary/40 bg-primary/5")}>
            <span className={cn(strong, "w-1/3")} />
            <span className={cn(soft, "w-10")} />
            <span className={cn("ml-auto h-3 w-10 rounded-full", i === 0 ? "bg-success/30" : "bg-muted")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

function ChaosReset() {
  return (
    <Window>
      <div className="flex items-center justify-between rounded-md border border-border p-2">
        <div className="space-y-1">
          <span className={cn(strong, "w-20")} />
          <span className={cn(line, "w-14")} />
        </div>
        <span className="h-6 w-20 rounded-md bg-destructive/85" />
      </div>
      <div className="flex items-center gap-2 rounded-md border border-success/40 bg-success/10 px-2 py-1.5">
        <span className="size-2 rounded-full bg-success" />
        <span className={cn(line, "w-3/5")} />
      </div>
    </Window>
  );
}

// ---- Hình lời chào SVG phẳng (480x176) ----

/** Lời chào tour chính: cụm máy chủ, cửa sổ dashboard có biểu đồ, thẻ cảnh báo và chip AI. */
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

/** Lời chào Chi tiết incident: thẻ tiến trình bên trái + kết luận & nút duyệt bên phải. */
function IncidentWelcome() {
  const card = "fill-card stroke-border";
  return (
    <svg viewBox="0 0 480 176" role="presentation" className="mx-auto h-auto w-full max-w-md">
      <ellipse cx={240} cy={154} rx={170} ry={13} className="fill-primary/10" />
      {/* cột tiến trình trái */}
      <rect x={84} y={24} width={118} height={122} rx={12} strokeWidth={1.5} className={card} />
      <line x1={106} y1={50} x2={106} y2={122} strokeWidth={2.5} className="stroke-primary/35" />
      {[48, 72, 96, 120].map((y, i) => (
        <g key={y}>
          <circle cx={106} cy={y} r={6} className={i < 2 ? "fill-primary" : i === 2 ? "fill-warning" : "fill-muted-foreground/30"} />
          <rect x={120} y={y - 3} width={i === 2 ? 64 : 54} height={6} rx={3} className={i <= 2 ? "fill-foreground/55" : "fill-muted-foreground/30"} />
        </g>
      ))}
      {/* thẻ kết luận phải */}
      <rect x={218} y={24} width={178} height={82} rx={12} strokeWidth={1.5} className={card} />
      <rect x={234} y={40} width={54} height={7} rx={3.5} className="fill-primary/40" />
      <rect x={234} y={56} width={136} height={8} rx={4} className="fill-foreground/60" />
      <rect x={234} y={72} width={104} height={6} rx={3} className="fill-muted-foreground/30" />
      {/* thanh độ tin cậy */}
      <rect x={234} y={88} width={44} height={5} rx={2.5} className="fill-primary" />
      <rect x={282} y={88} width={44} height={5} rx={2.5} className="fill-primary" />
      <rect x={330} y={88} width={44} height={5} rx={2.5} className="fill-primary/30" />
      {/* thanh nút duyệt + chat */}
      <g style={{ filter: "drop-shadow(0 4px 8px rgb(0 0 0 / 0.1))" }}>
        <rect x={218} y={116} width={102} height={30} rx={9} className="fill-primary" />
        <rect x={328} y={116} width={68} height={30} rx={9} strokeWidth={1.5} className={card} />
      </g>
      <rect x={242} y={128} width={54} height={6} rx={3} className="fill-primary-foreground/85" />
      <rect x={344} y={128} width={36} height={6} rx={3} className="fill-primary/60" />
    </svg>
  );
}

/** Lời chào Chi tiết kỹ thuật: thanh tab hai hàng, thẻ số liệu có đồ thị và danh sách bằng chứng. */
function TechWelcome() {
  const card = "fill-card stroke-border";
  return (
    <svg viewBox="0 0 480 176" role="presentation" className="mx-auto h-auto w-full max-w-md">
      <ellipse cx={240} cy={154} rx={170} ry={13} className="fill-primary/10" />
      {/* thanh tab */}
      <rect x={84} y={20} width={312} height={34} rx={9} className="fill-muted" />
      {[0, 1, 2, 3, 4].map((i) => (
        <rect key={i} x={90 + i * 61} y={26} width={55} height={22} rx={6} className={i === 0 ? "fill-primary" : "fill-card"} />
      ))}
      {/* thẻ số liệu */}
      <rect x={84} y={64} width={150} height={82} rx={12} strokeWidth={1.5} className={card} />
      <rect x={100} y={78} width={56} height={6} rx={3} className="fill-muted-foreground/30" />
      <rect x={100} y={92} width={40} height={9} rx={4.5} className="fill-foreground/60" />
      <polyline points="100,130 140,130 150,108 166,108 172,130 218,130" fill="none" strokeWidth={2.5} className="stroke-primary" />
      {/* danh sách bằng chứng */}
      <rect x={246} y={64} width={150} height={82} rx={12} strokeWidth={1.5} className={card} />
      {[82, 104, 126].map((y, i) => (
        <g key={y}>
          <rect x={262} y={y - 6} width={24} height={12} rx={4} className={i === 0 ? "fill-primary/30" : "fill-muted"} />
          <rect x={294} y={y - 3} width={i === 0 ? 86 : 70} height={6} rx={3} className={i === 0 ? "fill-foreground/55" : "fill-muted-foreground/30"} />
        </g>
      ))}
    </svg>
  );
}

/** Lời chào Chi phí LLM: thẻ KPI, biểu đồ cột theo ngày có đường ngân sách và chip $. */
function FinOpsWelcome() {
  const card = "fill-card stroke-border";
  return (
    <svg viewBox="0 0 480 176" role="presentation" className="mx-auto h-auto w-full max-w-md">
      <ellipse cx={240} cy={154} rx={170} ry={13} className="fill-primary/10" />
      {/* khung biểu đồ chính */}
      <rect x={110} y={28} width={250} height={118} rx={12} strokeWidth={1.5} className={card} />
      <rect x={128} y={44} width={76} height={7} rx={3.5} className="fill-foreground/55" />
      <rect x={128} y={56} width={118} height={5} rx={2.5} className="fill-muted-foreground/30" />
      {/* đường ngân sách nét đứt */}
      <line x1={128} y1={82} x2={340} y2={82} strokeWidth={2} strokeDasharray="5 5" className="stroke-warning" />
      {[
        { x: 136, h: 32, cls: "fill-primary/30" },
        { x: 164, h: 20, cls: "fill-primary/30" },
        { x: 192, h: 44, cls: "fill-primary/40" },
        { x: 220, h: 28, cls: "fill-primary/30" },
        { x: 248, h: 64, cls: "fill-warning" },
        { x: 276, h: 40, cls: "fill-primary/40" },
        { x: 304, h: 52, cls: "fill-primary" },
      ].map((b) => (
        <rect key={b.x} x={b.x} y={134 - b.h} width={18} height={b.h} rx={4} className={b.cls} />
      ))}
      {/* thẻ $ nổi */}
      <g style={{ filter: "drop-shadow(0 4px 8px rgb(0 0 0 / 0.12))" }}>
        <rect x={330} y={20} width={58} height={58} rx={16} strokeWidth={1.5} className="fill-card stroke-primary/40" />
      </g>
      <text x={359} y={57} textAnchor="middle" fontSize={26} fontWeight={800} className="fill-primary font-sans">
        $
      </text>
    </svg>
  );
}

/** Lời chào Thử nghiệm Chaos: dịch vụ + tia thử nghiệm có vòng bảo vệ & đồng hồ tự hoàn tác. */
function ChaosWelcome() {
  const card = "fill-card stroke-border";
  return (
    <svg viewBox="0 0 480 176" role="presentation" className="mx-auto h-auto w-full max-w-md">
      <ellipse cx={240} cy={154} rx={170} ry={13} className="fill-primary/10" />
      {/* cụm service mục tiêu */}
      {[34, 72, 110].map((y, i) => (
        <g key={y}>
          <rect x={92} y={y} width={116} height={28} rx={8} strokeWidth={1.5} className={card} />
          <circle cx={110} cy={y + 14} r={4.5} className={i === 1 ? "fill-warning" : "fill-success"} />
          <rect x={124} y={y + 11} width={62} height={6} rx={3} className="fill-foreground/50" />
        </g>
      ))}
      {/* đường nối tới bảng kiểm soát */}
      <line x1={208} y1={86} x2={266} y2={86} strokeWidth={2.5} strokeDasharray="5 4" className="stroke-primary" />
      <circle cx={237} cy={86} r={14} className="fill-primary/15" />
      <path d="M239 76 l-8 11 h7 l-2 9 l9 -12 h-7 z" className="fill-primary" />
      {/* thẻ kịch bản + đồng hồ 10 phút */}
      <rect x={266} y={32} width={128} height={108} rx={12} strokeWidth={1.5} className={card} />
      <rect x={282} y={48} width={64} height={7} rx={3.5} className="fill-foreground/55" />
      <rect x={282} y={62} width={94} height={6} rx={3} className="fill-muted-foreground/30" />
      <rect x={282} y={80} width={94} height={22} rx={6} className="fill-primary/12" />
      <circle cx={297} cy={91} r={5} className="fill-primary" />
      <rect x={309} y={88} width={52} height={6} rx={3} className="fill-primary" />
      <rect x={282} y={112} width={44} height={16} rx={6} className="fill-success/20" />
      <rect x={332} y={112} width={44} height={16} rx={6} className="fill-destructive/20" />
    </svg>
  );
}

// ---- Hình tour theo trang: danh sách incident, phê duyệt, kho tri thức, audit, đánh giá ----

/** Lời chào trang: dùng lại hình màn tương ứng của tour chính, thu hẹp lại cho cân với modal lớn. */
function welcomeOf(Screen: () => ReactNode) {
  function PageWelcome() {
    return (
      <div className="mx-auto w-full max-w-xs">
        <Screen />
      </div>
    );
  }
  return PageWelcome;
}

/** Hàng thẻ số liệu, thẻ thứ 2 được tô. */
function PageKpi() {
  return (
    <Window>
      <div className="grid grid-cols-4 gap-1.5 rounded-md ring-1 ring-primary/30 p-1">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-1.5", i === 1 && "border-primary/40 bg-primary/5")}>
            <span className={cn(line, "w-2/3")} />
            <span className={cn(i === 1 ? accent : strong, "h-2.5 w-1/2")} />
          </div>
        ))}
      </div>
      <div className="space-y-1.5 rounded-md border border-border p-2 opacity-60">
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-3/4")} />
      </div>
    </Window>
  );
}

/** Ô tìm kiếm có kính lúp + kết quả khớp. */
function PageSearch() {
  return (
    <Window>
      <div className="flex items-center gap-2 rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5">
        <span className="size-2.5 rounded-full border-2 border-primary" />
        <span className={cn(strong, "w-1/4")} />
        <span className="h-2.5 w-px bg-primary" />
      </div>
      <div className="space-y-1.5">
        {[0, 1].map((i) => (
          <div key={i} className={cn("flex items-center gap-2 rounded-md border border-border px-2 py-1.5", i === 0 && "border-primary/40")}>
            <span className={cn(i === 0 ? soft : line, "w-8")} />
            <span className={cn(line, "w-1/3")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

/** Hàng ô chọn bộ lọc, một ô đang chọn. */
function PageFilters() {
  return (
    <Window>
      <div className="grid grid-cols-4 gap-1.5">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="space-y-1">
            <span className={cn(line, "w-1/2")} />
            <div className={cn("flex h-4 items-center justify-between rounded-md border border-border px-1", i === 1 && "border-primary/50 bg-primary/5")}>
              <span className={cn(i === 1 ? accent : line, "w-2/3")} />
              <span className="size-1.5 rotate-45 border-r border-b border-muted-foreground/60" />
            </div>
          </div>
        ))}
      </div>
      <div className="space-y-1.5 opacity-60">
        {[0, 1].map((i) => (
          <div key={i} className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <span className={cn(strong, "w-1/4")} />
            <span className={cn(line, "w-1/3")} />
          </div>
        ))}
      </div>
    </Window>
  );
}

/** Bảng: hàng tiêu đề xám + dòng đang trỏ chuột. */
function PageTable() {
  return (
    <Window>
      <div className="overflow-hidden rounded-md border border-border">
        <div className="flex gap-2 bg-muted px-2 py-1.5">
          {["w-1/5", "w-1/4", "w-1/6", "w-1/5"].map((w, i) => (
            <span key={i} className={cn(line, w)} />
          ))}
        </div>
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("flex items-center gap-2 border-t border-border px-2 py-1.5", i === 1 && "bg-primary/8")}>
            <span className={cn(strong, "w-1/5")} />
            <span className={cn(line, "w-1/4")} />
            <span className={cn("h-2.5 w-8 rounded-full", i === 0 ? "bg-critical/30" : "bg-warning/30")} />
            {i === 1 ? <span className="ml-auto size-2 rotate-45 border-t-2 border-r-2 border-primary" /> : null}
          </div>
        ))}
      </div>
    </Window>
  );
}

/** Thanh tab kèm số đếm. */
function PageTabs() {
  return (
    <Window>
      <div className="flex w-fit gap-1 rounded-md bg-muted p-1 ring-1 ring-primary/30">
        {[0, 1, 2].map((i) => (
          <span key={i} className={cn("flex h-4 items-center gap-1 rounded-sm px-1.5", i === 0 ? "bg-card" : "")}>
            <span className={cn(i === 0 ? strong : line, "w-8")} />
            <span className={cn("h-2.5 w-3 rounded-full", i === 0 ? "bg-primary" : "bg-muted-foreground/25")} />
          </span>
        ))}
      </div>
      <div className="space-y-1.5 rounded-md border border-border p-2">
        <span className={cn(strong, "w-1/3")} />
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-2/3")} />
      </div>
    </Window>
  );
}

/** Nút xuất file + tờ CSV dạng lưới. */
function PageExport() {
  return (
    <Window>
      <div className="flex items-center gap-3">
        <div className="grid flex-1 grid-cols-3 gap-px overflow-hidden rounded-md border border-border bg-border">
          {Array.from({ length: 9 }, (_, i) => (
            <span key={i} className={cn("h-3", i < 3 ? "bg-success/20" : "bg-card")} />
          ))}
        </div>
        <span className="flex h-6 w-16 items-center justify-center gap-1 rounded-md border border-primary/50 bg-primary/10">
          <span className="h-2 w-0.5 rounded-full bg-primary" />
          <span className={cn(accent, "w-6")} />
        </span>
      </div>
    </Window>
  );
}

function MemoryContent() {
  return (
    <Window>
      <TabRow active={1} count={4} />
      <div className="space-y-1.5 rounded-md border border-primary/40 bg-primary/5 p-2">
        <div className="flex items-center gap-2">
          <span className={cn(strong, "w-1/3")} />
          <span className="ml-auto h-3.5 w-10 rounded-md border border-border bg-card" />
        </div>
        <span className={cn(line, "w-full")} />
        <span className={cn(line, "w-4/5")} />
      </div>
    </Window>
  );
}

function EvalHero() {
  return (
    <Window>
      <div className="relative flex h-16 items-end gap-2 rounded-md border border-border px-3 pt-3 pb-1.5">
        <span className="pointer-events-none absolute inset-x-2 top-5 border-t border-dashed border-success" />
        {[78, 45, 38, 30].map((h, i) => (
          <span key={i} className="relative w-full">
            <span className={cn("block w-full rounded-sm", i === 0 ? "bg-primary" : "bg-primary/30")} style={{ height: `${h * 0.5}px` }} />
            <span className="absolute -top-1.5 left-1/2 h-3 w-px -translate-x-1/2 bg-foreground/40" />
          </span>
        ))}
      </div>
    </Window>
  );
}

function EvalBeyond() {
  return (
    <Window>
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-1.5", i === 0 && "border-primary/40 bg-primary/5")}>
            <span className={cn(line, "w-2/3")} />
            <span className={cn(i === 0 ? accent : strong, "h-2.5 w-1/2")} />
          </div>
        ))}
      </div>
      <div className="space-y-1 rounded-md border border-border p-2">
        {[80, 60, 35].map((w, i) => (
          <span key={i} className={cn(bar, "h-2", i === 0 ? "bg-primary" : "bg-primary/30")} style={{ width: `${w}%` }} />
        ))}
      </div>
    </Window>
  );
}

function EvalOutside() {
  return (
    <Window>
      <div className="grid grid-cols-3 gap-1.5">
        {[0, 1, 2].map((i) => (
          <div key={i} className={cn("space-y-1.5 rounded-md border border-border p-1.5", i === 1 && "border-primary/40 bg-primary/5")}>
            <span className={cn(strong, "w-2/3")} />
            {[0, 1].map((j) => (
              <div key={j} className="flex items-center gap-1">
                <span className={cn(line, "w-1/2")} />
                <span className={cn("ml-auto size-1.5 rounded-full", i === 2 && j === 1 ? "bg-warning" : "bg-success")} />
              </div>
            ))}
          </div>
        ))}
      </div>
    </Window>
  );
}

function EvalTable() {
  return (
    <Window>
      <div className="flex items-center gap-1.5 rounded-md border border-primary/40 bg-primary/5 px-2 py-1.5">
        <span className="size-1.5 rotate-45 border-r border-b border-primary" />
        <span className={cn(strong, "w-1/3")} />
      </div>
      <div className="grid grid-cols-4 gap-px overflow-hidden rounded-md border border-border bg-border">
        {Array.from({ length: 12 }, (_, i) => (
          <span key={i} className={cn("h-2.5", i < 4 ? "bg-muted" : "bg-card")} />
        ))}
      </div>
    </Window>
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
  finops: FinOps,
  chaos: Chaos,
  evaluation: Evaluation,
  settings: Settings,
  incidentWelcome: IncidentWelcome,
  incidentCommander: IncidentCommander,
  incidentViews: IncidentViews,
  incidentProgress: IncidentProgress,
  incidentStage: IncidentStage,
  techWelcome: TechWelcome,
  techTabs: TechTabs,
  techOverview: TechOverview,
  techProposals: TechProposals,
  techSuspects: TechSuspects,
  techAnalysis: TechAnalysis,
  techTrace: TechTrace,
  techAlerts: TechAlerts,
  techEvidence: TechEvidence,
  techSources: TechSources,
  techTimeline: TechTimeline,
  techPostmortem: TechPostmortem,
  finopsWelcome: FinOpsWelcome,
  finopsRange: FinOpsRange,
  finopsKpi: FinOpsKpi,
  finopsDaily: FinOpsDaily,
  finopsBreakdown: FinOpsBreakdown,
  finopsTables: FinOpsTables,
  chaosWelcome: ChaosWelcome,
  chaosStatus: ChaosStatus,
  chaosFilters: ChaosFilters,
  chaosTable: ChaosTable,
  chaosReset: ChaosReset,
  incidentsWelcome: welcomeOf(Incidents),
  approvalsWelcome: welcomeOf(Approvals),
  memoryWelcome: welcomeOf(Memory),
  auditWelcome: welcomeOf(Audit),
  evalWelcome: welcomeOf(Evaluation),
  pageKpi: PageKpi,
  pageSearch: PageSearch,
  pageFilters: PageFilters,
  pageTable: PageTable,
  pageTabs: PageTabs,
  pageExport: PageExport,
  memoryContent: MemoryContent,
  evalHero: EvalHero,
  evalBeyond: EvalBeyond,
  evalOutside: EvalOutside,
  evalTable: EvalTable,
};

export function TourArtwork({ art, className }: { art: TourArt; className?: string }) {
  const Art = ART[art];
  return (
    <div aria-hidden className={cn("rounded-xl bg-muted/50 p-3", className)}>
      <Art />
    </div>
  );
}
