// Số liệu các thẻ thống kê màn danh sách incident (MVP-11 v1_2 + G6-10). Thuần, có unit test (kpi.test.ts); mọi số tính
// từ GET /incidents đã tải sẵn. "Đang mở" và "service bị ảnh hưởng" dùng định nghĩa chung ở
// components/incident-display.ts để khớp trang Tổng quan. Review post-mortem đọc `review_status` backend tính (G6-9).
import { affectedServices, isOpenIncident } from "@/components/incident-display";
import type { Incident, ReviewStatus } from "@/lib/types";

function isToday(iso: string | null, now: Date): boolean {
  if (!iso) return false;
  const d = new Date(iso);
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
}

export function computeKpis(incidents: (Incident & { review_status?: ReviewStatus | null })[], now = new Date()) {
  const open = incidents.filter(isOpenIncident);
  const services = affectedServices(open);
  const review = (s: ReviewStatus) => incidents.filter((i) => i.review_status === s).length;
  const changesRequested = review("changes_requested");
  return {
    open: open.length,
    newToday: incidents.filter((i) => isToday(i.opened_at, now)).length,
    awaiting: incidents.filter((i) => i.status === "awaiting_approval").length,
    services,
    resolvedToday: incidents.filter((i) => i.status === "resolved" && isToday(i.resolved_at, now)).length,
    failed: incidents.filter((i) => i.status === "failed").length,
    /** "Cần post-mortem" (v2.39): luật / Team Lead bắt buộc mà SRE chưa lưu (pending) + bị trả lại (changes_requested). */
    postmortemDue: review("pending") + changesRequested,
    changesRequested,
    /** Incident đã kết thúc không cần post-mortem (luật mặc định hoặc Team Lead đóng sớm). */
    notRequired: review("not_required"),
    /** "Chờ review": SRE đã lưu, chờ Team Lead đóng / trả lại. */
    inReview: review("in_review"),
  };
}
