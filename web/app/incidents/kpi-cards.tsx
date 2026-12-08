// 5 thẻ thống kê đầu màn danh sách incident (MVP-11 v1_2; G6-10 thêm "Chờ post-mortem" + "Chờ review"; v2.39: "Cần post-mortem";
// G6-18: số chờ duyệt thành dòng chú thích của "Incident đang mở"). Mọi số tính từ GET /incidents đã tải sẵn
// (kpi.ts), không gọi thêm API và không có số ước lượng (uptime / SLA / AC@1 không có trong backend nên không hiện).
// Giao diện dùng StatCard chung, cùng form với Nhật ký audit / Kho tri thức.
import { CircleCheckIcon, EyeIcon, FileTextIcon, ServerIcon, TriangleAlertIcon } from "lucide-react";

import { StatCard } from "@/components/stat-card";
import type { IncidentListItem } from "@/lib/types";

import { computeKpis } from "./kpi";

/** Cỡ số như trang Nhật ký audit; chỉ thu lại khi cả hàng 5 thẻ bị hẹp. */
const STAT_VALUE = "@max-[66rem]/stats:text-2xl";

/** `loading` = lần tải đầu đang chạy; tải lỗi mà chưa có dữ liệu thì hiện "—" thay vì skeleton mãi (spec F7). */
export function KpiCards({ incidents, loading = incidents === null }: { incidents: IncidentListItem[] | null; loading?: boolean }) {
  const k = incidents ? computeKpis(incidents) : null;
  return (
    <div className="@container/stats">
      <section aria-label="Thống kê incident" className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5 min-[1400px]:gap-4">
        <StatCard
          label="Incident đang mở"
          icon={TriangleAlertIcon}
          tone="critical"
          valueClassName={STAT_VALUE}
          loading={loading && !k}
          value={k?.open ?? "—"}
          note={k ? (k.awaiting ? `${k.awaiting} đang chờ duyệt` : "Không có gì chờ duyệt") : undefined}
          hint={`Incident còn đang mở: chưa được xử lý, chưa bị từ chối, hết hạn hay thất bại.${k ? ` Hôm nay có ${k.newToday} incident được tạo, tính cả incident đã đóng.` : ""}`}
        />
        <StatCard
          label="Service ảnh hưởng"
          icon={ServerIcon}
          tone="warning"
          valueClassName={STAT_VALUE}
          loading={loading && !k}
          value={k?.services.length ?? "—"}
          note={k ? (k.services.length ? "Của incident đang mở" : "Không có service nào") : undefined}
          hint={`Số service có alert hoặc được xác định là nguyên nhân gốc trong các incident đang mở.${k?.services.length ? ` Gồm: ${k.services.join(", ")}.` : ""}`}
        />
        <StatCard
          label="Chờ review"
          icon={EyeIcon}
          tone="violet"
          valueClassName={STAT_VALUE}
          loading={loading && !k}
          value={k?.inReview ?? "—"}
          note={k ? (k.inReview ? "Chờ Team Lead review" : "Không có bản nào chờ") : undefined}
          hint="Post-mortem SRE đã lưu, chờ Team Lead đóng hoặc trả lại."
        />
        <StatCard
          label="Cần post-mortem"
          icon={FileTextIcon}
          tone="info"
          valueClassName={STAT_VALUE}
          loading={loading && !k}
          value={k?.postmortemDue ?? "—"}
          note={k ? (k.changesRequested ? `${k.changesRequested} bị trả lại, cần sửa` : `${k.notRequired} incident không cần viết`) : undefined}
          hint="Post-mortem là bản tổng kết sau sự cố. Số này gồm bản bắt buộc mà SRE chưa lưu và bản bị Team Lead trả lại."
        />
        <StatCard
          label="Đã xử lý hôm nay"
          icon={CircleCheckIcon}
          tone="success"
          valueClassName={STAT_VALUE}
          loading={loading && !k}
          value={k?.resolvedToday ?? "—"}
          note={k ? (k.failed ? `${k.failed} thất bại cần xem lại` : "Không có incident thất bại") : undefined}
          hint="Incident được xử lý xong trong ngày hôm nay. Dòng bên dưới đếm mọi incident thất bại, không riêng hôm nay."
        />
      </section>
    </div>
  );
}
