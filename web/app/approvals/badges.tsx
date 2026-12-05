// Badge cột Tác động và Trạng thái của trang Phê duyệt (G5-41), cùng khung StateBadge với toàn site.
import {
  CircleCheckIcon,
  CircleHelpIcon,
  CircleXIcon,
  FileClockIcon,
  SignalHighIcon,
  SignalLowIcon,
  SignalMediumIcon,
  type LucideIcon,
} from "lucide-react";

import { PROPOSAL_STATUS_ICON_CLASS, StateBadge } from "@/components/incident-badges";
import { PROPOSAL_STATUS_LABEL } from "@/components/incident-display";
import { cn } from "@/lib/utils";

import { IMPACT_LABEL, TAB_LABEL, type ApprovalTab, type Impact, type ListedStatus } from "./data";

const RED = "border-critical/30 bg-critical/10 text-critical";
const ORANGE = "border-high/30 bg-high/10 text-high";
const YELLOW = "border-warning/30 bg-warning/10 text-warning";
const GREEN = "border-success/30 bg-success/10 text-success";
const GRAY = "border-border bg-muted text-muted-foreground";

const IMPACT_STYLE: Record<Impact, { icon: LucideIcon; className: string }> = {
  high: { icon: SignalHighIcon, className: RED },
  medium: { icon: SignalMediumIcon, className: ORANGE },
  low: { icon: SignalLowIcon, className: GREEN },
  unknown: { icon: CircleHelpIcon, className: GRAY },
};

export function ImpactBadge({ impact, title }: { impact: Impact; title?: string }) {
  const { icon, className } = IMPACT_STYLE[impact];
  return (
    <StateBadge icon={icon} className={className} title={title}>
      {IMPACT_LABEL[impact]}
    </StateBadge>
  );
}

const DECISION_STYLE: Record<ApprovalTab, { icon: LucideIcon; className: string }> = {
  pending: { icon: FileClockIcon, className: YELLOW },
  approved: { icon: CircleCheckIcon, className: GREEN },
  rejected: { icon: CircleXIcon, className: RED },
};

/**
 * Quyết định của Team Lead (3 giá trị theo tab). Đã duyệt và đã thực thi xong thì chỉ cần huy hiệu; đang chạy hoặc chạy
 * lỗi mới ghi thêm bên dưới: huy hiệu xanh không được che mất việc chạy lỗi.
 */
export function DecisionBadge({ tab, status }: { tab: ApprovalTab; status: ListedStatus }) {
  const { icon, className } = DECISION_STYLE[tab];
  const failed = status === "rolled_back" || status === "escalated";
  return (
    <div className="flex flex-col items-start gap-1">
      <StateBadge icon={icon} className={className} iconClassName={tab === "approved" ? PROPOSAL_STATUS_ICON_CLASS.executed : undefined}>
        {TAB_LABEL[tab]}
      </StateBadge>
      {tab === "approved" && status !== "executed" ? (
        <span className={cn("text-xs", failed ? "font-medium text-critical" : "text-muted-foreground")}>
          {PROPOSAL_STATUS_LABEL[status]}
        </span>
      ) : null}
    </div>
  );
}
