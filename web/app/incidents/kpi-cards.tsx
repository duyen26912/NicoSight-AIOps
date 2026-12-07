// 6 thẻ thống kê đầu màn danh sách incident (MVP-11 v1_2; G6-10 thêm "Chờ post-mortem" + "Chờ review"; v2.39: "Cần post-mortem"). Mọi số tính
// từ GET /incidents đã tải sẵn (kpi.ts), không gọi thêm API và không có số ước lượng (uptime / SLA / AC@1 không có
// trong backend nên không hiện). Giao diện dùng StatCard chung (cùng Tổng quan / Chaos).
import { ActivityIcon, CircleCheckIcon, EyeIcon, FileClockIcon, FilePenLineIcon, LayersIcon } from "lucide-react";

import { StatCard } from "@/components/stat-card";
import type { IncidentListItem } from "@/lib/types";

import { computeKpis } from "./kpi";

/** `loading` = lần tải đầu đang chạy; tải lỗi mà chưa có dữ liệu thì hiện "—" thay vì skeleton mãi (spec F7). */
export function KpiCards({ incidents, loading = incidents === null }: { incidents: IncidentListItem[] | null; loading?: boolean }) {
  const k = incidents ? computeKpis(incidents) : null;
  return (
    <section aria-label="Thống kê incident" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      <StatCard
        label="Incident đang mở"
        icon={ActivityIcon}
        tone="critical"
        loading={loading && !k}
        value={k?.open ?? "—"}
        footnote={k ? `${k.newToday} incident mới hôm nay` : undefined}
      />
      <StatCard
        label="Chờ duyệt"
        icon={FileClockIcon} // = icon badge Pending approval
        tone="warning"
        loading={loading && !k}
        value={k?.awaiting ?? "—"}
        footnote={k ? (k.awaiting ? "Đang chờ Team Lead duyệt" : "Không có đề xuất nào") : undefined}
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
      <StatCard
        label="Cần post-mortem"
        icon={FilePenLineIcon}
        tone="neutral"
        loading={loading && !k}
        value={k?.postmortemDue ?? "—"}
        footnote={
          k
            ? k.changesRequested
              ? `${k.changesRequested} bị trả lại, cần sửa`
              : `${k.notRequired} incident đã kết thúc không cần post-mortem`
            : undefined
        }
      />
      <StatCard
        label="Chờ review"
        icon={EyeIcon}
        tone="info"
        loading={loading && !k}
        value={k?.inReview ?? "—"}
        footnote={k ? (k.inReview ? "Post-mortem chờ Team Lead review" : "Không có post-mortem nào chờ review") : undefined}
      />
    </section>
  );
}
