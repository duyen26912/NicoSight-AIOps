// Gọi API cho màn Audit log (MVP-16): GET /audit (src/api/audit.py), chỉ đọc, mới nhất trước.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc mock sinh từ model backend (web/lib/mocks/audit.json).
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { AuditLog } from "@/lib/types";

/** Spec §8: tải 200 bản ghi mới nhất; "Tải bản ghi cũ hơn" thêm từng 200, tối đa 1000 (giới hạn `limit` của backend,
 *  không có offset). Lọc + phân trang ở client (giống MVP-11). */
export const AUDIT_PAGE = 200;
export const AUDIT_LIMIT = 1000;

export async function getAuditLog(limit = AUDIT_PAGE): Promise<AuditLog> {
  if (USE_MOCKS) {
    const log = structuredClone(mocks.audit);
    return { ...log, items: log.items.slice(0, limit) };
  }
  return api<AuditLog>(`/audit?limit=${limit}`);
}
