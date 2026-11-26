// 4 thẻ thống kê đầu màn danh sách incident (MVP-11 v1_2). Mọi số tính từ GET /incidents đã tải sẵn,
// không gọi thêm API và không có số ước lượng (uptime / SLA / AC@1 không có trong backend nên không hiện).
// Giao diện dùng StatCard chung (cùng Tổng quan / Chaos); "đang mở" và "service bị ảnh hưởng" dùng định nghĩa
// chung ở components/incident-display.ts để số liệu khớp với trang Tổng quan.
import { BellRingIcon, CircleCheckIcon, HourglassIcon, LayersIcon } from "lucide-react";

import { affectedServices, isOpenIncident } from "@/components/incident-display";
import { StatCard } from "@/components/stat-card";
import type { Incident } from "@/lib/types";

function isToday(iso: string | null, now: Date): boolean {
  if (!iso) return false;
  const d = new Date(iso);
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
}

export function computeKpis(incidents: Incident[], now = new Date()) {
  const open = incidents.filter(isOpenIncident);
  const services = affectedServices(open);
  return {
    open: open.length,
    newToday: incidents.filter((i) => isToday(i.opened_at, now)).length,
    awaiting: incidents.filter((i) => i.status === "awaiting_approval").length,
    services,
    resolvedToday: incidents.filter((i) => i.status === "resolved" && isToday(i.resolved_at, now)).length,
    failed: incidents.filter((i) => i.status === "failed").length,
  };
}

/** `loading` = lần tải đầu đang chạy; tải lỗi mà chưa có dữ liệu thì hiện "—" thay vì skeleton mãi (spec F7). */
export function KpiCards({ incidents, loading = incidents === null }: { incidents: Incident[] | null; loading?: boolean }) {
  const k = incidents ? computeKpis(incidents) : null;
  return (
    <section aria-label="Thống kê incident" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Incident đang mở"
        icon={BellRingIcon}
        tone="critical"
        loading={loading && !k}
        value={k?.open ?? "—"}
        footnote={k ? `${k.newToday} incident mới hôm nay` : undefined}
      />
      <StatCard
        label="Chờ duyệt"
        icon={HourglassIcon} // = icon badge Awaiting approval
        tone="warning"
        loading={loading && !k}
        value={k?.awaiting ?? "—"}
        footnote={
          k ? (
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-full bg-warning" aria-hidden />
              Chờ Team Lead duyệt
            </span>
          ) : undefined
        }
      />
      <StatCard
        label="Service bị ảnh hưởng"
        icon={LayersIcon}
        tone="info"
        loading={loading && !k}
        value={k?.services.length ?? "—"}
        footnote={k ? (k.services.length ? k.services.join(", ") : "Không có incident đang mở") : undefined}
      />
      <StatCard
        label="Đã xử lý hôm nay"
        icon={CircleCheckIcon}
        tone="success"
        loading={loading && !k}
        value={k?.resolvedToday ?? "—"}
        footnote={k ? (k.failed ? `${k.failed} incident thất bại cần xem lại` : "Không có incident thất bại") : undefined}
      />
    </section>
  );
}
