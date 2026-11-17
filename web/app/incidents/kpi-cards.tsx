// 4 thẻ thống kê đầu màn danh sách incident (MVP-11 v1_2). Mọi số tính từ GET /incidents đã tải sẵn,
// không gọi thêm API và không có số ước lượng (uptime / SLA / AC@1 không có trong backend nên không hiện).
import { BellRingIcon, CircleCheckIcon, LayersIcon, ShieldCheckIcon, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card, CardAction, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { Incident, IncidentStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Trạng thái kết thúc: incident không còn "đang mở". */
const CLOSED: IncidentStatus[] = ["resolved", "rejected", "expired", "failed"];

function isToday(iso: string | null, now: Date): boolean {
  if (!iso) return false;
  const d = new Date(iso);
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
}

export function computeKpis(incidents: Incident[], now = new Date()) {
  const open = incidents.filter((i) => !CLOSED.includes(i.status));
  // Gồm cả root cause (có thể không phát alert), khớp với cách dropdown Service / bộ lọc tính (filters.ts).
  const services = [...new Set(open.flatMap((i) => (i.root_cause ? [i.root_cause, ...i.services] : i.services)))];
  return {
    open: open.length,
    newToday: incidents.filter((i) => isToday(i.opened_at, now)).length,
    awaiting: incidents.filter((i) => i.status === "awaiting_approval").length,
    services,
    resolvedToday: incidents.filter((i) => i.status === "resolved" && isToday(i.resolved_at, now)).length,
    failed: incidents.filter((i) => i.status === "failed").length,
  };
}

export function KpiCards({ incidents }: { incidents: Incident[] | null }) {
  const k = incidents ? computeKpis(incidents) : null;
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <KpiCard
        title="Incident đang mở"
        icon={BellRingIcon}
        tone="text-red-600 bg-red-50 dark:bg-red-950 dark:text-red-300"
        value={k?.open}
        note={k ? `${k.newToday} incident mới hôm nay` : null}
      />
      <KpiCard
        title="Chờ duyệt"
        icon={ShieldCheckIcon}
        tone="text-amber-600 bg-amber-50 dark:bg-amber-950 dark:text-amber-300"
        value={k?.awaiting}
        note={
          k ? (
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-full bg-amber-400" aria-hidden />
              Chờ Team Lead duyệt
            </span>
          ) : null
        }
      />
      <KpiCard
        title="Service bị ảnh hưởng"
        icon={LayersIcon}
        tone="text-sky-600 bg-sky-50 dark:bg-sky-950 dark:text-sky-300"
        value={k?.services.length}
        note={k ? (k.services.length ? k.services.join(", ") : "Không có incident đang mở") : null}
      />
      <KpiCard
        title="Đã xử lý hôm nay"
        icon={CircleCheckIcon}
        tone="text-emerald-600 bg-emerald-50 dark:bg-emerald-950 dark:text-emerald-300"
        value={k?.resolvedToday}
        note={k ? (k.failed ? `${k.failed} incident thất bại cần xem lại` : "Không có incident thất bại") : null}
      />
    </div>
  );
}

function KpiCard({
  title,
  icon: Icon,
  tone,
  value,
  note,
}: {
  title: string;
  icon: LucideIcon;
  tone: string;
  value: number | undefined;
  note: ReactNode;
}) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription>{title}</CardDescription>
        {/* Card size="sm" ép CardTitle về text-sm nên số lớn dùng div riêng. */}
        <div className="text-3xl leading-tight font-semibold tabular-nums">
          {value === undefined ? <Skeleton className="h-9 w-12" /> : value}
        </div>
        <CardAction>
          <span className={cn("flex size-9 items-center justify-center rounded-lg", tone)}>
            <Icon className="size-5" aria-hidden />
          </span>
        </CardAction>
      </CardHeader>
      <CardContent className="truncate text-xs text-muted-foreground">
        {note ?? <Skeleton className="h-4 w-28" />}
      </CardContent>
    </Card>
  );
}
