// Badge trạng thái / mức độ của màn chi tiết incident (MVP-12).
import type { IncidentStatus, ProposalStatus, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

import {
  PROPOSAL_STATUS_CLASS,
  PROPOSAL_STATUS_LABEL,
  SEVERITY_CLASS,
  SEVERITY_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./display";

const pill = "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";

export function StatusBadge({ status, className }: { status: IncidentStatus; className?: string }) {
  return <span className={cn(pill, STATUS_CLASS[status], className)}>{STATUS_LABEL[status]}</span>;
}

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <span className={cn("inline-flex rounded px-2 py-0.5 text-xs font-semibold", SEVERITY_CLASS[severity], className)}>
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

export function ProposalStatusBadge({ status, className }: { status: ProposalStatus; className?: string }) {
  return <span className={cn(pill, PROPOSAL_STATUS_CLASS[status], className)}>{PROPOSAL_STATUS_LABEL[status]}</span>;
}
