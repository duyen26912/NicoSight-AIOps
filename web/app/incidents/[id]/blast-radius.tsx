// Phạm vi ảnh hưởng của đề xuất (G5-35): service · pod · có rớt request · thời gian, kèm cơ sở tính. Dùng ở card Đề xuất,
// hộp xác nhận duyệt và card NicoSight (Đề xuất / Duyệt). Số do backend tính; null = thiếu dữ liệu, không đoán.
import { formatDateTime } from "@/components/incident-display";
import { DISRUPTION_LABEL, estimateText, podsText, servicesText } from "@/lib/blast";
import type { Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

export function BlastRadiusView({ p, detailed = false, pendingLabel = "Chưa ước lượng" }: { p: Proposal; detailed?: boolean; pendingLabel?: string }) {
  const b = p.blast_radius;
  if (!b) return <span className="text-muted-foreground">{pendingLabel}</span>;
  const tone = b.disruption === "brief" ? "text-warning" : b.disruption === "unknown" ? "text-muted-foreground" : "text-success";
  return (
    <span className="inline-flex flex-col gap-0.5">
      <span>
        {servicesText(b)} · {podsText(b)} · <span className={cn(tone)}>{(DISRUPTION_LABEL[b.disruption] ?? DISRUPTION_LABEL.unknown).toLowerCase()}</span>
      </span>
      <span>Thời gian: {estimateText(b)}</span>
      {/* G6-17: số liệu của lúc nào (tạo đề xuất / tính lại khi gửi duyệt); đề xuất cũ không ghi thì thôi */}
      {b.computed_at ? (
        <span className="text-xs font-normal text-muted-foreground">Tính lúc {formatDateTime(b.computed_at)}</span>
      ) : null}
      {detailed ? (
        <span className="text-xs font-normal text-muted-foreground">
          {b.services_basis ? <>Service: {b.services_basis}. </> : null}
          {b.disruption_basis ? <>Gián đoạn: {b.disruption_basis}.</> : null}
        </span>
      ) : null}
    </span>
  );
}
