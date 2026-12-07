// JSON mẫu theo contract MVP-02, sinh bằng `python scripts/gen_api_mocks.py` (đừng sửa tay file .json).
// Dùng để dựng UI khi backend chưa có endpoint (đang trả 501), vd. bật bằng NEXT_PUBLIC_USE_MOCKS=1.
import type {
  AgentTrace, AuditLog, ChaosScenario, DemoLoginInfo, EvalSummary, TurnstileInfo, ChaosStatus, FinOpsSummary, IncidentContext, IncidentDetail, IncidentListItem, User, ApiErrorBody,
  ErrorCode, ChatSessionSummary, ChatSessionDetail,
  KnowledgeSummary, PostMortem, PostMortemMemoryPage, RejectionPage, RunbookDetail, RunbookSummary,
} from "../types";

import demoLoginDisabled from "./auth.demo_login.disabled.json";
import demoLoginEnabled from "./auth.demo_login.enabled.json";
import turnstileDisabled from "./auth.turnstile.disabled.json";
import turnstileEnabled from "./auth.turnstile.enabled.json";
import auditIncidentResolved from "./audit.incident.resolved.json";
import audit from "./audit.json";
import chaosScenarios from "./chaos.scenarios.json";
import chaosStatus from "./chaos.status.json";
import contextAwaitingApproval from "./context.awaiting_approval.json";
import contextRealPodFailure from "./context.real_pod_failure.json";
import chatSessions from "./chat.sessions.json";
import chatSessionDetail from "./chat.session.detail.json";
import errors from "./errors.json";
import evalSummary from "./eval.summary.json";
import finopsSummary from "./finops.summary.json";
import awaitingApproval from "./incident.awaiting_approval.json";
import draftProposal from "./incident.draft_proposal.json";
import expired from "./incident.expired.json";
import noAction from "./incident.no_action.json";
import resolved from "./incident.resolved.json";
import uncertain from "./incident.uncertain.json";
import podGone from "./incident.pod_gone.json";
import realPodFailure from "./incident.real_pod_failure.json";
import incidents from "./incidents.json";
import knowledgeRejections from "./knowledge.rejections.json";
import knowledgePostmortems from "./knowledge.postmortems.json";
import runbookMemoryOom from "./knowledge.runbook.rb-02-memory-oom.json";
import knowledgeRunbooks from "./knowledge.runbooks.json";
import knowledgeSummary from "./knowledge.summary.json";
import lead1 from "./me.lead1.json";
import sre1 from "./me.sre1.json";
import sre2 from "./me.sre2.json";
import postmortemClosed from "./postmortem.closed.json";
import postmortemDraft from "./postmortem.draft.json";
import postmortemSaved from "./postmortem.saved.json";
import postmortemUnused from "./postmortem.unused.json";
import traceAwaitingApproval from "./trace.awaiting_approval.json";
import traceEmpty from "./trace.empty.json";
import traceRealPodFailure from "./trace.real_pod_failure.json";

// G6-17: realPodFailure = inc-016e3985a6, dữ liệu thật của testing (06/12) để review chất lượng evidence.
const details = [awaitingApproval, draftProposal, uncertain, noAction, resolved, expired, realPodFailure, podGone] as unknown as IncidentDetail[];

export const mocks = {
  /** GET /chat/sessions và GET /chat/sessions/{id} (G6-12): ví dụ contract; chế độ mock chat mặc định không có lịch sử. */
  chatHistory: { sessions: chatSessions as unknown as ChatSessionSummary[], detail: chatSessionDetail as unknown as ChatSessionDetail },
  incidents: incidents as unknown as IncidentListItem[], // kèm review_status (G6-9)
  /** Chi tiết theo id: awaiting_approval (proposal pending), draft_proposal, uncertain, no_action (G5-20), resolved. */
  incidentById: Object.fromEntries(details.map((d) => [d.id, d])) as Record<string, IncidentDetail>,
  me: { sre1: sre1 as User, sre2: sre2 as User, lead1: lead1 as User },
  /** GET /auth/demo-login (G5-23 / G5-24): lúc bật (3 tài khoản) và lúc tắt. */
  demoLogin: { enabled: demoLoginEnabled as DemoLoginInfo, disabled: demoLoginDisabled as DemoLoginInfo },
  /** GET /auth/turnstile (G5-25): bật với site key thử của Cloudflare (luôn qua), và tắt. */
  turnstile: { enabled: turnstileEnabled as TurnstileInfo, disabled: turnstileDisabled as TurnstileInfo },
  /** GET /incidents/{id}/context (G5-22): bối cảnh của incident chờ duyệt; incident khác dùng lại (đổi id). */
  incidentContext: contextAwaitingApproval as unknown as IncidentContext,
  /** G6-17: bối cảnh riêng theo incident (incident không có ở đây dùng `incidentContext`). */
  contextById: { "inc-016e3985a6": contextRealPodFailure } as unknown as Record<string, IncidentContext>,
  /** GET /incidents/{id}/trace (G5-30): trace đủ của incident chờ duyệt (inc-7f3a9c21d0) và trace rỗng. */
  trace: { done: traceAwaitingApproval as unknown as AgentTrace, empty: traceEmpty as unknown as AgentTrace },
  /** G6-17: trace riêng theo incident, ngoài trace của incident chờ duyệt. */
  traceById: { "inc-016e3985a6": traceRealPodFailure } as unknown as Record<string, AgentTrace>,
  chaosScenarios: chaosScenarios as unknown as ChaosScenario[],
  chaosStatus: chaosStatus as unknown as ChaosStatus,
  audit: audit as unknown as AuditLog,
  /** GET /audit?incident_id= (G5-04): audit của incident đã xử lý, gồm incident.view và lần approve bị chặn. */
  auditByIncident: { "inc-9a0b1c2d3e": auditIncidentResolved } as unknown as Record<string, AuditLog>,
  /** GET /incidents/inc-9a0b1c2d3e/postmortem (G5-03): bản nháp tự sinh (revision 0) và bản SRE đã lưu (revision 1).
   *  G6-9: `unused` bị Team Lead trả lại (changes_requested), `closed` = bản đã lưu sau khi Team Lead đóng review. */
  postmortem: {
    closed: postmortemClosed as unknown as PostMortem,
    draft: postmortemDraft as unknown as PostMortem,
    saved: postmortemSaved as unknown as PostMortem,
    unused: postmortemUnused as unknown as PostMortem,
  },
  errors: errors as unknown as Record<ErrorCode, ApiErrorBody>,
  /** GET /finops/summary?days=7 (G5-02): 3 incident (1 chạy lại chẩn đoán, 1 lượt timeout), 4 câu chat của 3 người. */
  finops: finopsSummary as unknown as FinOpsSummary,
  /** GET /eval/summary (G5-45): chính eval/results/dashboard.json đã commit. */
  evaluation: evalSummary as unknown as EvalSummary,
  /** Trang Memory (G4-14 / G4-15): 3 lý do reject (2 còn hiệu lực, 1 đã thu hồi), 7 runbook, chi tiết rb-02. */
  knowledge: {
    summary: knowledgeSummary as unknown as KnowledgeSummary,
    rejections: knowledgeRejections as unknown as RejectionPage,
    postmortems: knowledgePostmortems as unknown as PostMortemMemoryPage,
    runbooks: knowledgeRunbooks as unknown as RunbookSummary[],
    runbookById: { "rb-02-memory-oom": runbookMemoryOom } as unknown as Record<string, RunbookDetail>,
  },
};
