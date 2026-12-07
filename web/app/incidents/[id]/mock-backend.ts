// Backend giả cho màn chi tiết khi NEXT_PUBLIC_USE_MOCKS=1 (MVP-12): dữ liệu lấy từ lib/mocks, giữ trong bộ nhớ tab.
// Mô phỏng ĐÚNG thứ tự kiểm tra và thông điệp lỗi của src/hitl/policy.py (SoD → vai trò → hạn → trạng thái)
// để dựng được cả nhánh lỗi 403 / 409 / 410 / 422 mà không cần backend. Không phải nơi chứa luật thật.
import { ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";
import type {
  AgentTrace,
  AuditLog,
  CommanderRequest,
  Incident,
  IncidentContext,
  IncidentDetail,
  IncidentStatus,
  PostMortem,
  PostMortemMemoryItem,
  PostMortemReview,
  PostMortemUpdate,
  Proposal,
  ProposalCreate,
  ReviewRequest,
  User,
} from "@/lib/types";

import {
  deriveReviewStatus,
  isIncidentEnded,
  memoryServiceError,
  postmortemRequirement,
  reviewReasonError,
  SECTION_LABEL,
} from "./postmortem";

const TTL_MS = 15 * 60 * 1000;
const EXECUTION_MS = 4000; // mô phỏng rollout ~ vài giây
const DNS1123 = /^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/;

const INCIDENT_STATUS_FOR: Partial<Record<Proposal["status"], IncidentStatus>> = {
  pending: "awaiting_approval",
  executing: "executing",
  executed: "resolved",
  rolled_back: "failed",
  escalated: "failed",
  rejected: "rejected",
  expired: "expired",
};

// Chi tiết đủ (alerts, rca, proposals) cho incident có file mock; incident chỉ có trong danh sách thì dựng tối thiểu.
const store = new Map<string, IncidentDetail>();
for (const inc of mocks.incidents) {
  const detail = mocks.incidentById[inc.id];
  store.set(inc.id, structuredClone(detail ?? { ...inc, alerts: [], rca: null, proposals: [] }));
}
// File mock ghi giờ cố định (11/2026) nên đề xuất chờ duyệt hết hạn ngay lần đọc đầu: dời về "vừa gửi 2 phút trước"
// để mock xem được màn chờ duyệt (đếm ngược, "Đã gửi duyệt · chờ Team Lead").
for (const inc of store.values()) {
  for (const p of inc.proposals) {
    if (p.status !== "pending") continue;
    const sent = Date.now() - 2 * 60_000;
    p.submitted_at = new Date(sent).toISOString();
    p.expires_at = new Date(sent + 15 * 60_000).toISOString();
  }
}

let actor: User | null = null;
/** Màn chi tiết gọi khi user đổi: mock kiểm vai trò / SoD theo user này (như cookie session ở backend thật). */
export function setMockActor(user: User | null): void {
  actor = user;
}

const nowIso = () => new Date().toISOString();
const clone = <T>(v: T): T => structuredClone(v);

function requireActor(): User {
  if (!actor) throw new ApiError(401, "UNAUTHENTICATED", "Chưa đăng nhập");
  return actor;
}

function requireRole(user: User, role: User["role"], what: string): void {
  if (user.role !== role) {
    throw new ApiError(403, "ROLE_FORBIDDEN", `Chỉ ${role === "lead" ? "Team Lead" : "SRE"} được ${what}`);
  }
}

function findProposal(id: string): { inc: IncidentDetail; p: Proposal } {
  for (const inc of store.values()) {
    const p = inc.proposals.find((x) => x.id === id);
    if (p) return { inc, p };
  }
  throw new ApiError(404, "NOT_FOUND", "Đề xuất không tồn tại");
}

function event(inc: IncidentDetail, p: Proposal, kind: string, message: string): void {
  const status = INCIDENT_STATUS_FOR[p.status];
  if (status) inc.status = status;
  if (status === "resolved") inc.resolved_at = nowIso();
  inc.timeline.push({ at: nowIso(), kind, message, alert_id: null });
}

/** Hết hạn tính lười như backend: mỗi lần đọc, pending quá 15 phút → expired. */
function expireDue(): void {
  const now = Date.now();
  for (const inc of store.values()) {
    for (const p of inc.proposals) {
      if (p.status === "pending" && p.expires_at && Date.parse(p.expires_at) <= now) {
        p.status = "expired";
        event(inc, p, "proposal_expired", `${p.id} hết hạn sau 15 phút`);
      }
    }
  }
}

export function mockGetIncident(id: string): IncidentDetail {
  expireDue();
  const inc = store.get(id);
  if (!inc) throw new ApiError(404, "NOT_FOUND", "incident không tồn tại");
  // G6-9: như backend, review_status tính lúc đọc từ kho post-mortem + review (đổi ngay sau khi lưu / review).
  return { ...clone(inc), review_status: reviewStatusFor(inc) };
}

/** GET /incidents/{id}/trace (G5-31): mock chỉ có trace của incident chờ duyệt; incident khác trả trace rỗng. */
export function mockGetIncidentTrace(id: string, generation?: number): AgentTrace {
  if (!store.get(id)) throw new ApiError(404, "NOT_FOUND", "incident không tồn tại");
  const { done: pending, empty } = mocks.trace;
  const done = mocks.traceById[id] ?? pending; // G6-17: trace riêng theo incident
  const known = done.incident_id === id && (generation === undefined || done.generations.includes(generation));
  return clone(known ? done : { ...empty, incident_id: id });
}

export function mockGetIncidentContext(id: string): IncidentContext {
  if (!store.get(id)) throw new ApiError(404, "NOT_FOUND", "incident không tồn tại");
  return { ...clone(mocks.contextById[id] ?? mocks.incidentContext), incident_id: id };
}

export function mockCreateProposal(incidentId: string, body: ProposalCreate): Proposal {
  const user = requireActor();
  requireRole(user, "sre", "tạo đề xuất");
  const inc = store.get(incidentId);
  if (!inc) throw new ApiError(404, "NOT_FOUND", "Incident không tồn tại");
  if (inc.status === "resolved") throw new ApiError(409, "INVALID_STATE", "Incident đã resolved, không tạo đề xuất mới");
  if (!DNS1123.test(body.target)) {
    throw new ApiError(403, "ACTION_NOT_ALLOWED", `Đối tượng '${body.target}' không phải tên Deployment hợp lệ`);
  }
  if (body.action === "scale" && (body.replicas == null || body.replicas < 1 || body.replicas > 3)) {
    throw new ApiError(422, "VALIDATION_ERROR", "scale cần replicas trong [1, 3]");
  }
  const restart = body.action === "rollout_restart";
  const p: Proposal = {
    ...body,
    replicas: restart ? null : body.replicas,
    id: `p_${Math.random().toString(16).slice(2, 10)}`,
    incident_id: incidentId,
    namespace: "boutique",
    status: "draft",
    created_by: user.username,
    rationale: "",
    previous_replicas: restart ? null : 1,
    dry_run: {
      ok: true,
      output: `deployment.apps/${body.target} ${restart ? "restarted" : "scaled"} (server dry run)`,
    },
    rollback: restart
      ? "Không cần đổi spec; theo dõi rollout, lỗi thì escalate cho người"
      : `Scale ${body.target} về 1 replica`,
    blast_radius: null,
    requester: null,
    approver: null,
    comment: null,
    reject_reason: null,
    recheck: null,
    execution_output: null,
    error: null,
    created_at: nowIso(),
    submitted_at: null,
    expires_at: null,
    decided_at: null,
    finished_at: null,
  };
  inc.proposals.unshift(p);
  inc.timeline.push({ at: nowIso(), kind: "proposal_created", message: `${user.username} tạo ${p.id}`, alert_id: null });
  return clone(p);
}

export function mockSubmitProposal(id: string): Proposal {
  const user = requireActor();
  expireDue();
  const { inc, p } = findProposal(id);
  requireRole(user, "sre", "gửi duyệt");
  if (p.status !== "draft" && p.status !== "expired") {
    throw new ApiError(409, "INVALID_STATE", `Chỉ gửi duyệt được đề xuất draft / expired (hiện: ${p.status})`);
  }
  if (!p.dry_run?.ok) throw new ApiError(409, "INVALID_STATE", "Dry-run chưa đạt, không gửi duyệt được");
  if (inc.commander && inc.commander !== user.username) {
    throw new ApiError(403, "NOT_COMMANDER", `Chỉ Incident Commander (${inc.commander}) được gửi duyệt đề xuất của incident này`);
  }
  if (!inc.commander) setCommander(inc, user.username, "commander_assigned", `${user.username} tự nhận Incident Commander khi gửi duyệt đề xuất`);
  const now = Date.now();
  Object.assign(p, {
    status: "pending",
    requester: user.username,
    submitted_at: new Date(now).toISOString(),
    expires_at: new Date(now + TTL_MS).toISOString(),
  } satisfies Partial<Proposal>);
  event(inc, p, "proposal_submitted", `${user.username} gửi duyệt ${p.id}`);
  return clone(p);
}

// ---------------- Incident Commander (G5-21): cùng thứ tự kiểm như src/hitl/policy.py ----------------
const MOCK_SRE = new Set(["sre1", "sre2"]);

function setCommander(inc: IncidentDetail, who: string, kind: string, message: string): void {
  inc.commander = who;
  inc.commander_since = nowIso();
  inc.timeline.push({ at: nowIso(), kind, message, alert_id: null });
}

/** v2.41 (policy.check_commander_open): incident đã xử lý xong không cần IC. */
const closedError = () => new ApiError(409, "INVALID_STATE", "Incident đã xử lý xong: không cần nhận / chuyển Incident Commander");

export function mockSetCommander(id: string, body: CommanderRequest): Incident {
  const user = requireActor();
  const inc = store.get(id);
  if (!inc) throw new ApiError(404, "NOT_FOUND", "Incident không tồn tại");
  if (body.action === "claim") {
    requireRole(user, "sre", "làm Incident Commander");
    if (inc.commander === user.username) throw new ApiError(409, "INVALID_STATE", "Bạn đang là Incident Commander của incident này");
    if (inc.commander) throw new ApiError(409, "COMMANDER_TAKEN", `Incident đã có Incident Commander: ${inc.commander}`);
    if (inc.status === "resolved") throw closedError();
    setCommander(inc, user.username, "commander_assigned", `${user.username} nhận làm Incident Commander`);
  } else {
    const to = body.to ?? "";
    const reason = (body.reason ?? "").trim();
    if (user.role !== "lead" && inc.commander !== user.username) {
      throw new ApiError(403, "NOT_COMMANDER", "Chỉ Incident Commander hiện tại hoặc Team Lead được chuyển IC");
    }
    if (reason.length < 3) throw new ApiError(422, "VALIDATION_ERROR", "Chuyển Incident Commander cần lý do (≥ 3 ký tự)");
    if (!MOCK_SRE.has(to)) throw new ApiError(422, "VALIDATION_ERROR", `${to} không phải tài khoản SRE`);
    if (to === inc.commander) throw new ApiError(409, "INVALID_STATE", `${to} đang là Incident Commander`);
    if (inc.status === "resolved") throw closedError();
    const verb = user.role === "lead" ? "giao" : "chuyển";
    setCommander(inc, to, "commander_transferred", `${user.username} ${verb} Incident Commander cho ${to}: ${reason}`);
  }
  const out: Partial<IncidentDetail> = clone(inc);
  delete out.alerts;
  delete out.rca;
  delete out.proposals;
  return out as Incident;
}

function checkDecide(user: User, p: Proposal, verb: string): void {
  if (p.requester && p.requester === user.username) {
    throw new ApiError(403, "SELF_APPROVAL_FORBIDDEN", "Người duyệt phải là Team Lead và khác người gửi duyệt (SoD)");
  }
  requireRole(user, "lead", verb);
  if (p.status === "expired") {
    throw new ApiError(410, "PROPOSAL_EXPIRED", "Đề xuất đã hết hạn 15 phút, SRE cần gửi lại");
  }
  if (p.status !== "pending") {
    throw new ApiError(409, "INVALID_STATE", `Chỉ ${verb} được đề xuất đang chờ duyệt (hiện: ${p.status})`);
  }
}

export function mockApproveProposal(id: string, comment?: string | null): Proposal {
  const user = requireActor();
  expireDue();
  const { inc, p } = findProposal(id);
  checkDecide(user, p, "duyệt");
  Object.assign(p, {
    status: "executing",
    approver: user.username,
    comment: comment ?? null,
    decided_at: nowIso(),
    recheck: { policy: "pass", dry_run: "pass" },
  } satisfies Partial<Proposal>);
  event(inc, p, "proposal_approved", `${user.username} duyệt ${p.id}`);
  setTimeout(() => {
    p.status = "executed";
    p.finished_at = nowIso();
    p.execution_output =
      p.action === "scale"
        ? `deployment.apps/${p.target} scaled to ${p.replicas}`
        : `deployment "${p.target}" successfully rolled out`;
    event(inc, p, "proposal_executed", `${p.id} thực thi xong`);
  }, EXECUTION_MS);
  return clone(p);
}

export function mockRejectProposal(id: string, reason: string): Proposal {
  const user = requireActor();
  expireDue();
  const { inc, p } = findProposal(id);
  if (reason.trim().length < 3) {
    throw new ApiError(422, "VALIDATION_ERROR", "Bắt buộc ghi lý do từ chối (ít nhất 3 ký tự)");
  }
  checkDecide(user, p, "từ chối");
  Object.assign(p, {
    status: "rejected",
    approver: user.username,
    reject_reason: reason.trim(),
    decided_at: nowIso(),
  } satisfies Partial<Proposal>);
  event(inc, p, "proposal_rejected", `${user.username} từ chối ${p.id}: ${p.reject_reason}`);
  return clone(p);
}

// ---------- Post-mortem + Hoạt động (G5-05) ----------
// Mô phỏng src/api/postmortem.py: GET sinh bản nháp (revision 0) lần đầu, PUT kiểm vai trò → base_revision → lưu.
// Để dựng nhánh 409 POSTMORTEM_CONFLICT mà không cần hai người: gõ "/409" vào phần Dòng thời gian rồi Lưu — mock coi như
// một SRE khác vừa lưu bản mới (revision tăng, chữ của họ khác chữ bạn).
const postmortems = new Map(
  [mocks.postmortem.saved, mocks.postmortem.unused].map((pm) => [pm.incident_id, clone(pm)]),
);
const postmortemFixtures = new Map(mocks.knowledge.postmortems.items.map((item) => [item.incident_id, item]));
/** G6-9: các lần review theo incident (cũ trước), chỉ thêm như bảng postmortem_reviews. */
const reviewLog = new Map(
  [mocks.postmortem.saved, mocks.postmortem.unused].map((pm) => [pm.incident_id, clone(pm.reviews ?? [])]),
);

function reviewStatusFor(inc: IncidentDetail) {
  return deriveReviewStatus(inc.status, postmortems.get(inc.id)?.revision ?? 0, reviewLog.get(inc.id) ?? [], postmortemRequirement(inc) !== null);
}

/** Bản lưu kèm review_status + reviews hiện tại (như GET / PUT / review của backend). */
function withReview(inc: IncidentDetail, pm: PostMortem): PostMortem {
  return {
    ...clone(pm),
    review_status: reviewStatusFor(inc),
    reviews: clone(reviewLog.get(inc.id) ?? []),
    required_reason: postmortemRequirement(inc), // v2.39
  };
}

function requireEnded(id: string): IncidentDetail {
  const inc = store.get(id);
  if (!inc) throw new ApiError(404, "NOT_FOUND", "incident không tồn tại");
  if (!isIncidentEnded(inc.status)) {
    throw new ApiError(409, "INCIDENT_NOT_ENDED", "Incident chưa kết thúc, chưa có post-mortem");
  }
  return inc;
}

function postmortemMarkdown(id: string, sections: PostMortem["sections"]): string {
  const parts = (Object.keys(SECTION_LABEL) as (keyof typeof SECTION_LABEL)[])
    .map((key) => "## " + SECTION_LABEL[key] + "\n\n" + sections[key]);
  return ["# Post-mortem " + id, ...parts].join("\n\n") + "\n";
}

export function mockGetPostMortem(id: string): PostMortem {
  requireActor();
  const inc = requireEnded(id);
  const pm = postmortems.get(id);
  if (pm) return withReview(inc, pm);
  return withReview(inc, draftPostMortem(inc));
}

function draftPostMortem(inc: IncidentDetail): PostMortem {
  const id = inc.id;
  const rca = inc.rca;
  const service = rca?.confidence !== "uncertain" ? rca?.root_cause ?? null : null;
  const sections = {
    timeline: inc.timeline.map((event) => "- " + event.message).join("\n"),
    root_cause: rca?.summary ?? "Chưa xác định nguyên nhân gốc.",
    remediation: "",
    outcome: "",
  };
  return {
    incident_id: id, status: "draft", revision: 0, sections, markdown: postmortemMarkdown(id, sections),
    generated_at: nowIso(), saved_by: null, saved_at: null,
    memory: { use: !!service, service, fault_type: service ? rca?.fault_type ?? null : null, remediation: "unknown" },
    review_status: null, reviews: [], required_reason: null, // withReview điền
  };
}

export function mockSavePostMortem(id: string, body: PostMortemUpdate): PostMortem {
  const user = requireActor();
  requireRole(user, "sre", "sửa post-mortem");
  const inc = requireEnded(id);
  const current = mockGetPostMortem(id);
  if (current.review_status === "closed") { // G6-9: đóng review rồi thì khóa
    throw new ApiError(409, "POSTMORTEM_CLOSED", "Post-mortem đã được Team Lead đóng review; muốn sửa thì Team Lead mở lại");
  }
  if (body.sections.timeline.includes("/409")) {
    const other: PostMortem = {
      ...current,
      status: "saved",
      revision: current.revision + 1,
      saved_by: "sre2",
      saved_at: nowIso(),
      sections: { ...current.sections, outcome: `${current.sections.outcome}\n\n(bản do sre2 vừa lưu)` },
    };
    postmortems.set(id, other);
    throw new ApiError(409, "POSTMORTEM_CONFLICT", "Post-mortem đã được người khác lưu, hãy tải lại bản mới");
  }
  if (body.base_revision !== current.revision) {
    throw new ApiError(409, "POSTMORTEM_CONFLICT", "Post-mortem đã được người khác lưu, hãy tải lại bản mới");
  }
  if (body.memory) {
    const error = memoryServiceError(body.memory);
    if (error) throw new ApiError(422, "VALIDATION_ERROR", error);
  }
  const saved: PostMortem = {
    ...current,
    status: "saved",
    revision: current.revision + 1,
    sections: clone(body.sections),
    markdown: postmortemMarkdown(id, body.sections),
    saved_by: user.username,
    saved_at: nowIso(),
    memory: clone(body.memory ?? null),
  };
  postmortems.set(id, saved);
  inc.timeline.push({ at: nowIso(), kind: "postmortem_saved", message: `${user.username} lưu post-mortem revision ${saved.revision}`, alert_id: null });
  return withReview(inc, saved); // G6-9: có revision mới thì chờ Team Lead review (in_review)
}

// ---------- Review sau sự cố (G6-9) ----------
// Mô phỏng PostMortemService.review: 422 lý do → vai trò → 404 → chưa kết thúc / đóng khi chưa lưu → sai trạng thái →
// revision lệch. Để dựng 409 REVIEW_CONFLICT mà không cần hai người: ghi "/409" trong lý do — mock coi như sre2 vừa lưu
// revision mới trước khi bạn bấm.
const REVIEW_FROM = { close: "in_review", return: "in_review", reopen: "closed", waive: "pending", require: "not_required" } as const;
const REVIEW_KIND = {
  close: "review_closed",
  return: "review_returned",
  reopen: "review_reopened",
  waive: "review_waived",
  require: "review_required",
} as const;
const REVIEW_VERB = {
  close: "đóng",
  return: "trả lại",
  reopen: "mở lại",
  waive: "đóng không cần post-mortem",
  require: "yêu cầu post-mortem",
} as const;

export function mockReviewPostMortem(id: string, body: ReviewRequest): PostMortem {
  const user = requireActor();
  const reason = body.reason?.trim() || null;
  if (body.action !== "close" || reason !== null) {
    const error = reviewReasonError(reason ?? "");
    if (error) throw new ApiError(422, "VALIDATION_ERROR", error);
  }
  requireRole(user, "lead", "review post-mortem");
  const inc = store.get(id);
  if (!inc) throw new ApiError(404, "NOT_FOUND", "incident không tồn tại");
  const pm = postmortems.get(id);
  const current = pm?.revision ?? 0;
  const status = reviewStatusFor(inc);
  const verb = REVIEW_VERB[body.action];
  if (!isIncidentEnded(inc.status)) {
    throw new ApiError(409, "INCIDENT_NOT_ENDED", `Incident đang ở trạng thái ${inc.status}, chỉ có post-mortem khi đã kết thúc`);
  }
  if (body.action === "close" && !pm) {
    throw new ApiError(409, "POSTMORTEM_NOT_SAVED", "Chưa có post-mortem nào được SRE lưu, chưa đóng review được");
  }
  if (status !== REVIEW_FROM[body.action]) {
    throw new ApiError(409, "INVALID_REVIEW_TRANSITION", `Không ${verb} được khi review đang ở ${status}`);
  }
  if (pm && reason?.includes("/409")) {
    postmortems.set(id, { ...pm, revision: current + 1, saved_by: "sre2", saved_at: nowIso() });
    throw new ApiError(409, "REVIEW_CONFLICT", `Post-mortem đã có revision ${current + 1} (đang xem ${body.revision}); tải lại rồi review`);
  }
  if (body.revision !== current) {
    throw new ApiError(409, "REVIEW_CONFLICT", `Post-mortem đã có revision ${current} (đang xem ${body.revision}); tải lại rồi review`);
  }
  const log = reviewLog.get(id) ?? [];
  const revision = current > 0 ? current : null; // waive / require: chưa có revision (như backend, migration 014)
  const rv: PostMortemReview = { seq: log.length + 1, action: body.action, revision, reason, actor: user.username, at: nowIso() };
  reviewLog.set(id, [...log, rv]);
  const head = revision ? `${user.username} ${verb} review post-mortem (revision ${revision})` : `${user.username} ${verb}`;
  const message = `${head}${reason ? `: ${reason.slice(0, 200)}` : ""}`;
  inc.timeline.push({ at: rv.at, kind: REVIEW_KIND[body.action], message, alert_id: null });
  return withReview(inc, pm ?? draftPostMortem(inc));
}

/** Cùng kho revision với PUT post-mortem, để quay lại Memory thấy thay đổi vừa lưu. */
export function mockPostMortemItems(): PostMortemMemoryItem[] {
  const items: PostMortemMemoryItem[] = [];
  for (const pm of postmortems.values()) {
    if (!pm.saved_by || !pm.saved_at) continue;
    const fixture = postmortemFixtures.get(pm.incident_id);
    items.push({
      id: "pm-" + pm.incident_id,
      incident_id: pm.incident_id,
      revision: pm.revision,
      in_memory: pm.memory?.use === true,
      service: pm.memory?.service ?? null,
      fault_type: pm.memory?.fault_type ?? null,
      remediation: pm.memory?.remediation ?? null,
      content: pm.revision === fixture?.revision ? fixture.content : [pm.sections.root_cause, pm.sections.remediation, pm.sections.outcome].join("\n"),
      saved_by: pm.saved_by,
      saved_at: pm.saved_at,
      incident_status: store.get(pm.incident_id)?.status ?? null,
      cited_count: fixture?.cited_count ?? 0,
      last_cited_at: fixture?.last_cited_at ?? null,
      last_cited_incident_id: fixture?.last_cited_incident_id ?? null,
    });
  }
  return items.sort((a, b) => Date.parse(b.saved_at) - Date.parse(a.saved_at));
}

/** GET /audit?incident_id=: mock chỉ có bản ghi cho incident đã giải quyết; incident khác trả danh sách rỗng. */
export function mockGetIncidentAudit(id: string): AuditLog {
  requireActor();
  return clone(mocks.auditByIncident[id] ?? { items: [], chain_ok: true, broken_at: null });
}
