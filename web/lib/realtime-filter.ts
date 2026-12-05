// Sự kiện WS nào làm tải lại dữ liệu nào (G5-31). Thuần — có unit test.
import type { IncidentEvent } from "@/lib/realtime";

const resync = (e: IncidentEvent) => e.type === "ready" || e.type === "sync.required";

/** Danh sách / chi tiết incident. Bỏ `diagnosis.step`: một lần chẩn đoán phát vài chục sự kiện loại này. */
export function refetchesIncident(event: IncidentEvent, incidentId?: string): boolean {
  if (resync(event)) return true;
  return event.type !== "diagnosis.step" && (!incidentId || event.incident_id === incidentId);
}

/** Tab "Quá trình chẩn đoán": chỉ bước của incident đang xem (và lúc nối lại). */
export function refetchesTrace(event: IncidentEvent, incidentId: string): boolean {
  return resync(event) || (event.type === "diagnosis.step" && event.incident_id === incidentId);
}
