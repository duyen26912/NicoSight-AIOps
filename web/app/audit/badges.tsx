// Badge của màn Audit log, cùng khung với badge trạng thái toàn site (BADGE_BASE: cao 24px, icon 14px trước chữ):
// - Kết quả: OK xanh lá (circle-check) · Bị chặn đỏ (ban) · Lỗi cam (circle-alert) — màu token, không palette cứng.
// - Hành động: viền trung tính, KHÔNG màu riêng theo loại (chữ đã nói đủ; màu chỉ dành cho kết quả).
import { BanIcon, CircleAlertIcon, CircleCheckIcon, type LucideIcon } from "lucide-react";

import { BADGE_BASE, StateBadge } from "@/components/incident-badges";
import { Badge } from "@/components/ui/badge";

import { actionLabel, OUTCOME_CLASS, OUTCOME_LABEL, type AuditOutcome } from "./display";

const OUTCOME_ICON: Record<AuditOutcome, LucideIcon> = {
  ok: CircleCheckIcon,
  blocked: BanIcon,
  error: CircleAlertIcon,
};

export function OutcomeBadge({ outcome }: { outcome: AuditOutcome }) {
  return (
    <StateBadge icon={OUTCOME_ICON[outcome]} className={OUTCOME_CLASS[outcome]}>
      {OUTCOME_LABEL[outcome]}
    </StateBadge>
  );
}

export function ActionBadge({ action }: { action: string }) {
  return (
    <Badge variant="outline" className={BADGE_BASE}>
      {actionLabel(action)}
    </Badge>
  );
}
