// Badge cho enum backend (spec F5): Severity, IncidentStatus, ProposalStatus, Confidence — MỘT hệ thống icon cho cả site.
//
// Quy chuẩn (Enterprise Observability):
// - Khung chung BADGE_BASE: cao 24px · padding ngang 8px · bo 6px · chữ 12px medium · icon Lucide OUTLINE 14px
//   đặt TRƯỚC chữ, cách 6px. Trang dùng badge không tự đặt lại cao / padding / cỡ chữ (chỉ thêm khoảng cách bên ngoài).
// - Cùng một trạng thái → cùng icon + màu ở mọi trang (Incident status ↔ Proposal status ↔ Confidence):
//     Uncertain  (status + confidence) → CircleHelp, xám (giống hệt nhau)
//     Confidence → High circle-check xanh lá · Medium circle-minus cam · Uncertain circle-help xám
//     Pending approval ↔ Pending       → FileClock, vàng
//     Resolved ↔ Executed              → CircleCheck TÔ ĐẶC (vòng tròn xanh lá, dấu tick màu nền), xanh lá
//     Expired (incident + proposal)    → CalendarX, xám
// - Severity: badge đặc (solid) ở danh sách / chi tiết, nhạt (soft) ở chỗ dày đặc; icon riêng cho từng mức để không
//   phụ thuộc màu (người mù màu vẫn phân biệt được).
import {
  BanIcon,
  CircleAlertIcon,
  CircleArrowUpIcon,
  CircleCheckIcon,
  CircleDotIcon,
  CircleHelpIcon,
  CircleMinusIcon,
  CalendarXIcon,
  CircleXIcon,
  EyeIcon,
  FileClockIcon,
  FileMinusIcon,
  FilePenLineIcon,
  InfoIcon,
  LoaderCircleIcon,
  LockIcon,
  OctagonAlertIcon,
  PencilLineIcon,
  PlayIcon,
  TriangleAlertIcon,
  Undo2Icon,
  UserRoundCogIcon,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import {
  CONFIDENCE_CLASS,
  CONFIDENCE_LABEL,
  NEEDS_HUMAN_CLASS,
  NEEDS_HUMAN_LABEL,
  PROPOSAL_STATUS_CLASS,
  PROPOSAL_STATUS_LABEL,
  REVIEW_STATUS_CLASS,
  REVIEW_STATUS_LABEL,
  SEVERITY_CLASS,
  SEVERITY_FULL,
  SEVERITY_LABEL,
  SEVERITY_SOFT_CLASS,
  SEVERITY_TEXT_CLASS,
  STATUS_CLASS,
  STATUS_LABEL,
} from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import type { Confidence, IncidentStatus, ProposalStatus, ReviewStatus, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Khung chung mọi badge trạng thái (ghi đè h-5 / rounded-4xl / icon 12px của Badge gốc). */
export const BADGE_BASE =
  "h-6 gap-1.5 rounded-md px-2 text-xs leading-none font-medium [&>svg]:size-3.5! [&>svg]:shrink-0 [&>svg]:stroke-2";

/** Icon theo severity — outline, mỗi mức một hình. */
export const SEVERITY_ICON: Record<Severity, LucideIcon> = {
  critical: OctagonAlertIcon,
  error: CircleAlertIcon,
  warning: TriangleAlertIcon,
  info: InfoIcon,
};

export const STATUS_ICON: Record<IncidentStatus, LucideIcon> = {
  new: CircleDotIcon,
  diagnosing: LoaderCircleIcon,
  uncertain: CircleHelpIcon,
  awaiting_approval: FileClockIcon,
  executing: PlayIcon,
  resolved: CircleCheckIcon,
  rejected: BanIcon,
  expired: CalendarXIcon,
  failed: CircleXIcon,
};

/** Cùng icon với trạng thái incident tương ứng (pending = awaiting approval, executed = resolved, …). */
export const PROPOSAL_STATUS_ICON: Record<ProposalStatus, LucideIcon> = {
  draft: PencilLineIcon,
  pending: STATUS_ICON.awaiting_approval,
  executing: STATUS_ICON.executing,
  executed: STATUS_ICON.resolved,
  rejected: STATUS_ICON.rejected,
  expired: STATUS_ICON.expired,
  rolled_back: Undo2Icon,
  escalated: CircleArrowUpIcon,
};

/** G6-9: review post-mortem — chờ viết (bút) · chờ review (mắt) · cần sửa (quay lại) · đã đóng (khoá). */
export const REVIEW_STATUS_ICON: Record<ReviewStatus, LucideIcon> = {
  not_ended: CircleDotIcon,
  pending: FilePenLineIcon,
  not_required: FileMinusIcon,
  in_review: EyeIcon,
  changes_requested: Undo2Icon,
  closed: LockIcon,
};

/** Confidence: High = circle-check (xanh lá) · Medium = circle-minus (cam) · Uncertain = circle-help (xám). Outline. */
export const CONFIDENCE_ICON: Record<Confidence, { icon: LucideIcon; filled: boolean }> = {
  high: { icon: CircleCheckIcon, filled: false },
  medium: { icon: CircleMinusIcon, filled: false },
  uncertain: { icon: CircleHelpIcon, filled: false },
};

/** Badge trạng thái chung: icon trước chữ. Dùng cho badge phụ cùng kiểu (vd. "Không còn hiệu lực"). */
export function StateBadge({
  icon: Icon,
  className,
  iconClassName,
  title,
  children,
}: {
  icon: LucideIcon;
  className?: string;
  iconClassName?: string;
  title?: string;
  children: ReactNode;
}) {
  return (
    <Badge variant="outline" className={cn(BADGE_BASE, className)} title={title}>
      <Icon aria-hidden className={iconClassName} />
      {children}
    </Badge>
  );
}

/** `tone="solid"` (mặc định): danh sách / header chi tiết · `tone="soft"`: chỗ dày đặc (Tổng quan). */
export function SeverityBadge({
  severity,
  tone = "solid",
  className,
  title,
}: {
  severity: Severity;
  tone?: "solid" | "soft";
  className?: string;
  title?: string;
}) {
  const Icon = SEVERITY_ICON[severity];
  return (
    <Badge
      className={cn(BADGE_BASE, tone === "solid" ? SEVERITY_CLASS[severity] : SEVERITY_SOFT_CLASS[severity], className)}
      title={title ?? SEVERITY_FULL[severity]}
    >
      <Icon aria-hidden />
      {SEVERITY_LABEL[severity]}
    </Badge>
  );
}

/** Nhãn severity nằm trong một dòng chữ (không phải badge): cùng icon + màu chữ, cỡ icon 14px, cách 6px. */
export function SeverityText({ severity, className }: { severity: Severity; className?: string }) {
  const Icon = SEVERITY_ICON[severity];
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 font-medium [&>svg]:size-3.5 [&>svg]:shrink-0", SEVERITY_TEXT_CLASS[severity], className)}
      title={SEVERITY_FULL[severity]}
    >
      <Icon aria-hidden />
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

/**
 * Resolved / Executed: vòng tròn TÔ ĐẶC bằng màu chữ (xanh lá), dấu tick vẽ bằng màu nền để nổi lên trên vòng tròn.
 * (lucide circle-check = <circle> + <path> dấu tick.)
 */
const SOLID_CHECK = "fill-current [&>path]:stroke-background";

export const STATUS_ICON_CLASS: Partial<Record<IncidentStatus, string>> = {
  diagnosing: "motion-safe:animate-spin",
  resolved: SOLID_CHECK,
};

export const PROPOSAL_STATUS_ICON_CLASS: Partial<Record<ProposalStatus, string>> = {
  executed: SOLID_CHECK,
};

export function StatusBadge({
  status,
  needsHuman = false,
  className,
}: {
  status: IncidentStatus;
  /** G5-20: status `uncertain` nhưng đã xác định nguyên nhân (rca.no_action) → "Cần người xử lý" (needsHumanAction). */
  needsHuman?: boolean;
  className?: string;
}) {
  if (needsHuman && status === "uncertain") {
    return (
      <StateBadge icon={UserRoundCogIcon} className={cn(NEEDS_HUMAN_CLASS, className)}>
        {NEEDS_HUMAN_LABEL}
      </StateBadge>
    );
  }
  return (
    <StateBadge icon={STATUS_ICON[status]} className={cn(STATUS_CLASS[status], className)} iconClassName={STATUS_ICON_CLASS[status]}>
      {STATUS_LABEL[status]}
    </StateBadge>
  );
}

export function ProposalStatusBadge({ status, className }: { status: ProposalStatus; className?: string }) {
  return (
    <StateBadge
      icon={PROPOSAL_STATUS_ICON[status]}
      className={cn(PROPOSAL_STATUS_CLASS[status], className)}
      iconClassName={PROPOSAL_STATUS_ICON_CLASS[status]}
    >
      {PROPOSAL_STATUS_LABEL[status]}
    </StateBadge>
  );
}

export function ConfidenceBadge({ confidence, className }: { confidence: Confidence; className?: string }) {
  return (
    <StateBadge
      icon={CONFIDENCE_ICON[confidence].icon}
      iconClassName={cn(CONFIDENCE_ICON[confidence].filled && "fill-current")}
      className={cn(CONFIDENCE_CLASS[confidence], className)}
    >
      {CONFIDENCE_LABEL[confidence]}
    </StateBadge>
  );
}

/** Badge review post-mortem (G6-9); `not_ended` / null → không hiện gì (incident chưa kết thúc chưa có review). */
export function ReviewStatusBadge({ status, className }: { status: ReviewStatus | null | undefined; className?: string }) {
  if (!status || status === "not_ended") return null;
  return (
    <StateBadge icon={REVIEW_STATUS_ICON[status]} className={cn(REVIEW_STATUS_CLASS[status], className)} title="Review post-mortem">
      {REVIEW_STATUS_LABEL[status]}
    </StateBadge>
  );
}
