// Badge trạng thái / mức độ của incident và đề xuất — dựng trên shadcn Badge + token semantic.
import { Badge } from "@/components/ui/badge";
import {
  PROPOSAL_STATUS_CLASS,
  PROPOSAL_STATUS_LABEL,
  SEVERITY_CLASS,
  SEVERITY_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
} from "@/components/incident-display";
import type { IncidentStatus, ProposalStatus, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

export function StatusBadge({ status, className }: { status: IncidentStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn(STATUS_CLASS[status], className)}>
      {STATUS_LABEL[status]}
    </Badge>
  );
}

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  return <Badge className={cn("rounded-md font-semibold", SEVERITY_CLASS[severity], className)}>{SEVERITY_LABEL[severity]}</Badge>;
}

export function ProposalStatusBadge({ status, className }: { status: ProposalStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn(PROPOSAL_STATUS_CLASS[status], className)}>
      {PROPOSAL_STATUS_LABEL[status]}
    </Badge>
  );
}
