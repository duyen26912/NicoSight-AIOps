// Gọi API cho màn danh sách incident (MVP-11): GET /incidents (src/api/incidents.py), mới nhất trước.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc từ backend giả của màn chi tiết (MVP-12) để trạng thái đổi ở màn chi tiết
// (gửi duyệt, Accept, Cancel…) hiện lại đúng ở danh sách trong cùng tab.
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { Incident } from "@/lib/types";

import { mockGetIncident } from "./[id]/mock-backend";

/**
 * Lấy toàn bộ incident rồi lọc trạng thái ở client: cần đủ danh sách để đếm số incident theo từng trạng thái
 * trên thanh lọc. Khi số incident lớn thì chuyển sang `?status=` (backend đã hỗ trợ) + endpoint đếm riêng.
 */
export async function listIncidents(): Promise<Incident[]> {
  if (USE_MOCKS) {
    return mocks.incidents
      .map((inc) => mockGetIncident(inc.id))
      .sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at));
  }
  return api<Incident[]>("/incidents");
}
