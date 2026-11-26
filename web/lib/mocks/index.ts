// JSON mẫu theo contract MVP-02, sinh bằng `python scripts/gen_api_mocks.py` (đừng sửa tay file .json).
// Dùng để dựng UI khi backend chưa có endpoint (đang trả 501), vd. bật bằng NEXT_PUBLIC_USE_MOCKS=1.
import type {
  AuditLog, ChaosScenario, ChaosStatus, Incident, IncidentDetail, User, ApiErrorBody, ErrorCode,
  KnowledgeSummary, RejectionPage, RunbookDetail, RunbookSummary,
} from "../types";

import audit from "./audit.json";
import chaosScenarios from "./chaos.scenarios.json";
import chaosStatus from "./chaos.status.json";
import errors from "./errors.json";
import awaitingApproval from "./incident.awaiting_approval.json";
import draftProposal from "./incident.draft_proposal.json";
import resolved from "./incident.resolved.json";
import uncertain from "./incident.uncertain.json";
import incidents from "./incidents.json";
import knowledgeRejections from "./knowledge.rejections.json";
import runbookMemoryOom from "./knowledge.runbook.rb-02-memory-oom.json";
import knowledgeRunbooks from "./knowledge.runbooks.json";
import knowledgeSummary from "./knowledge.summary.json";
import lead1 from "./me.lead1.json";
import sre1 from "./me.sre1.json";

const details = [awaitingApproval, draftProposal, uncertain, resolved] as unknown as IncidentDetail[];

export const mocks = {
  incidents: incidents as unknown as Incident[],
  /** Chi tiết theo id: awaiting_approval (proposal pending), draft_proposal, uncertain, resolved. */
  incidentById: Object.fromEntries(details.map((d) => [d.id, d])) as Record<string, IncidentDetail>,
  me: { sre1: sre1 as User, lead1: lead1 as User },
  chaosScenarios: chaosScenarios as unknown as ChaosScenario[],
  chaosStatus: chaosStatus as unknown as ChaosStatus,
  audit: audit as unknown as AuditLog,
  errors: errors as unknown as Record<ErrorCode, ApiErrorBody>,
  /** Trang Memory (G4-14 / G4-15): 3 lý do reject (2 còn hiệu lực, 1 đã thu hồi), 7 runbook, chi tiết rb-02. */
  knowledge: {
    summary: knowledgeSummary as unknown as KnowledgeSummary,
    rejections: knowledgeRejections as unknown as RejectionPage,
    runbooks: knowledgeRunbooks as unknown as RunbookSummary[],
    runbookById: { "rb-02-memory-oom": runbookMemoryOom } as unknown as Record<string, RunbookDetail>,
  },
};
