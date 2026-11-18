// Gọi API cho màn Audit log (MVP-16): GET /audit (src/api/audit.py), chỉ đọc, mới nhất trước.
// NEXT_PUBLIC_USE_MOCKS=1 → đọc mock sinh từ model backend (web/lib/mocks/audit.json).
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { mocks } from "@/lib/mocks";
import type { AuditLog } from "@/lib/types";

/** Backend giới hạn `limit` tối đa 1000; lấy hết mức rồi lọc, phân trang ở client (giống MVP-11). */
export const AUDIT_LIMIT = 1000;

export async function getAuditLog(): Promise<AuditLog> {
  if (USE_MOCKS) return structuredClone(mocks.audit);
  return api<AuditLog>(`/audit?limit=${AUDIT_LIMIT}`);
}
