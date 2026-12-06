// Gọi API cho màn danh sách incident (MVP-11): GET /incidents (src/api/incidents.py), mới nhất trước.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc từ backend giả của màn chi tiết (MVP-12) để trạng thái đổi ở màn chi tiết
// (gửi duyệt, Accept, Cancel…) hiện lại đúng ở danh sách trong cùng tab.
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { IncidentListItem } from "@/lib/types";

import { mockGetIncident } from "./[id]/mock-backend";

/**
 * Lấy toàn bộ incident rồi lọc ở client (filters.ts): tìm kiếm và khoảng thời gian backend chưa hỗ trợ, thẻ KPI
 * cần đủ danh sách, và dropdown Service lấy từ dữ liệu. Khi số incident lớn thì đẩy `status` / `service` /
 * `severity` xuống query của GET /incidents (backend đã hỗ trợ) và thêm endpoint thống kê cho KPI.
 */
export async function listIncidents(): Promise<IncidentListItem[]> {
  if (USE_MOCKS) {
    return mocks.incidents
      .map((inc) => mockGetIncident(inc.id))
      .sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at));
  }
  return api<IncidentListItem[]>("/incidents"); // kèm review_status (G6-9)
}
