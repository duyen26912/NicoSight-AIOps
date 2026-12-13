// Kiểu dữ liệu của API /api/v1 — chép tay từ model Pydantic (contract MVP-02).
// Nguồn gốc: src/models/{incident,rca,proposal,auth,audit,chaos}.py. Đổi model thì sửa file này
// và chạy `python scripts/gen_api_mocks.py` để cập nhật web/lib/mocks/*.json.
// Thời gian là chuỗi ISO 8601 UTC.

// ---------- chung ----------
export interface ApiErrorBody {
  error: { code: ErrorCode | string; message: string };
}

export type ErrorCode =
  | "UNAUTHENTICATED" | "INVALID_CREDENTIALS" | "CAPTCHA_FAILED"
  | "ROLE_FORBIDDEN" | "SELF_APPROVAL_FORBIDDEN" | "ACTION_NOT_ALLOWED" | "FORBIDDEN"
  | "NOT_FOUND" | "INVALID_STATE" | "CHAOS_ALREADY_RUNNING"
  | "PROPOSAL_EXPIRED" | "CHAOS_COOLDOWN" | "VALIDATION_ERROR" | "NOT_IMPLEMENTED"
  | "ALREADY_RETRACTED" | "KNOWLEDGE_LEAK" | "KNOWLEDGE_UNAVAILABLE"
  | "INCIDENT_NOT_ENDED" | "POSTMORTEM_CONFLICT"
  // G6-9: review post-mortem sau sự cố
  | "POSTMORTEM_CLOSED" | "INCIDENT_NOT_RESOLVED" | "POSTMORTEM_NOT_SAVED" | "REVIEW_CONFLICT"
  | "INVALID_REVIEW_TRANSITION";

// ---------- auth ----------
export type Role = "sre" | "lead";

export interface User {
  username: string;
  role: Role;
  display_name: string;
}

export interface LoginRequest {
  username: string;
  password: string;
  /** G5-25: token Cloudflare Turnstile, bắt buộc khi GET /auth/turnstile báo bật. */
  turnstile_token?: string | null;
}

/** POST /auth/switch (G6-28): đang đăng nhập, chuyển sang tài khoản demo khác. */
export interface SwitchAccountRequest {
  username: string;
}

/** GET /auth/turnstile (G5-25): có cần widget Turnstile trên trang login không. `site_key` là khoá công khai. */
export interface TurnstileInfo {
  enabled: boolean;
  site_key: string | null;
}

/** GET /auth/demo-login (G5-23): đăng nhập nhanh cho buổi demo. Tắt thì `until` = null, `accounts` rỗng. */
export interface DemoLoginInfo {
  enabled: boolean;
  until: string | null;
  accounts: User[];
}

// ---------- incident ----------
export type IncidentStatus =
  | "new" | "diagnosing" | "uncertain" | "awaiting_approval"
  | "executing" | "resolved" | "rejected" | "expired" | "failed";

export type Severity = "critical" | "error" | "warning" | "info";

export interface Alert {
  id: string;
  source: "alertmanager" | "pagerduty" | "anomaly"; // anomaly: detector nền G4-01
  dedup_key: string;
  status: "firing" | "resolved";
  acknowledged: boolean;
  service: string | null;
  name: string;
  severity: Severity;
  signal: string | null;
  summary: string;
  starts_at: string;
  ends_at: string | null;
  received_at: string;
  labels: Record<string, string>;
  generator_url: string | null; // G6-17: generatorURL của Alertmanager (host nội bộ cluster, web chỉ lấy g0.expr)
  incident_id: string | null;
}

export interface TimelineEvent {
  at: string;
  kind: string;
  message: string;
  alert_id: string | null;
}

/** Phần tử của GET /incidents. */
export interface Incident {
  id: string;
  status: IncidentStatus;
  severity: Severity;
  services: string[];
  root_cause: string | null;
  confidence: Confidence | null;
  alert_ids: string[];
  opened_at: string;
  last_alert_at: string;
  resolved_at: string | null;
  /** Incident Commander (G5-21): username SRE chịu trách nhiệm; null = chưa có người nhận. */
  commander: string | null;
  commander_since: string | null;
  timeline: TimelineEvent[];
}

/** POST /incidents/{id}/commander (G5-21): SRE nhận IC, hoặc IC hiện tại / Team Lead chuyển IC (bắt buộc lý do). */
export interface CommanderRequest {
  action: "claim" | "transfer";
  to?: string | null;
  reason?: string | null;
}

/** Phần tử của GET /incidents (G6-9): kèm trạng thái review post-mortem, backend tính lúc đọc. */
export interface IncidentListItem extends Incident {
  review_status: ReviewStatus | null;
}

/** GET /incidents/{id}. */
export interface IncidentDetail extends IncidentListItem {
  alerts: Alert[];
  rca: RCAResult | null;
  proposals: Proposal[];
}

// ---------- RCA ----------
export type FaultType = "cpu" | "mem" | "disk" | "delay" | "loss" | "socket" | "pod_failure" | "code";
export type Confidence = "high" | "medium" | "uncertain";
export type EvidenceSource = "metrics" | "logs" | "traces" | "topology" | "changes"; // changes: G5-26.2, chỉ live
export type UncertainReason =
  | "insufficient_sources" | "path_invalid" | "no_consensus" | "budget_exceeded"
  | "timeout" | "no_suspects" | "error" | "not_implemented";

export interface Suspect {
  service: string;
  score: number;
  rank: number;
  first_anomaly_at: string | null;
  per_method: Record<string, number>; // vd. { baro: 0.91 }
}

export interface Evidence {
  id: string; // m-1 metrics, l-1 logs, t-1 traces, g-1 topology, c-1 changes (G5-26.2)
  source: EvidenceSource;
  service: string | null;
  text: string;
  observed_at: string | null;
  ref: Record<string, unknown>;
}

/** G5-26.2: thay đổi (sổ change_events) trong cửa sổ chẩn đoán và quan hệ với kết luận; code phân loại. */
export type ChangeRelation = "root_cause" | "propagation_path" | "suspect" | "not_involved" | "remediation";

export interface ChangeNote {
  evidence_id: string; // c-N trong evidence ledger
  service: string | null;
  at: string | null;
  text: string;
  source: string | null; // k8s | cicd | hitl | manual
  relation: ChangeRelation;
  cited: boolean; // agent đã trích làm bằng chứng
}

export interface RuledOut {
  service: string;
  reason: string;
  evidence_ids: string[];
}

/** Gợi ý khắc phục của agent (đã qua kiểm tra code); pipeline biến thành Proposal draft. */
export interface Recommendation {
  action: ProposalAction;
  target: string;
  replicas: number | null;
  rationale: string;
  expected_revision: number | null; // chỉ rollout_undo, code điền: revision của thay đổi được trích (G5-28)
  change_evidence_id?: string | null; // chỉ rollout_undo, code điền (G6-17): thay đổi c-N làm căn cứ
}

/** G5-19: kết luận chắc nhưng không có thao tác an toàn trong allowlist (không phải Proposal, không thực thi gì).
 *  `source = "system"`: code điền (gợi ý bị lọc, policy chặn, LLM bỏ trống); `"agent"`: LLM tự nêu. */
export type NoActionReason =
  | "no_safe_action"
  | "network_path"
  | "external_dependency"
  | "protected_target"
  | "policy_blocked"
  | "rejected_before";

export interface NoAction {
  reason: NoActionReason;
  explanation: string; // ≤ 500
  suggested_steps: string[]; // ≤ 5, bước cho người
  handoff: string | null; // team nên nhận
  source: "agent" | "system";
}

/** Tài liệu RAG kết luận dựa vào (G4-08), đã qua Verifier: chỉ ID có trong kết quả tra cứu của lượt chạy.
 *  Không phải bằng chứng của sự cố. Dashboard hiện ở trang chi tiết incident (G4-13). */
export interface Citation {
  source: "runbook" | "train_incident" | "rejection" | "postmortem"; // postmortem: memory live (G5-29.1)
  ref: string; // vd. rb-02-memory-oom#phan-biet, re1-ob-0002, pm-inc-9a0b1c2d3e
  title: string;
  excerpt: string; // đoạn trích đúng như kết quả tra cứu (≤ 600 ký tự)
  location: string; // vd. knowledge/runbooks/rb-02-memory-oom.md, rcaeval:re1-ob/re1-ob-0002
  score: number | null; // độ tương đồng lúc tra
}

export interface RCAResult {
  incident_id: string;
  mode: "live" | "replay";
  root_cause: string | null;
  fault_type: FaultType | null;
  confidence: Confidence;
  uncertain_reason: UncertainReason | null;
  top5: Suspect[];
  ranking: string[];
  evidence: Evidence[];
  propagation_path: string[];
  ruled_out: RuledOut[];
  summary: string;
  references: string[]; // = citations[].ref
  citations: Citation[];
  recommendation: Recommendation | null; // luôn null khi uncertain
  // G5-19: luôn null khi uncertain, không bao giờ cùng recommendation. Status incident vẫn `uncertain` (phương án A).
  // Tuỳ chọn vì RCA lưu trước G5-19 không có trường này.
  no_action?: NoAction | null;
  // G5-26.2: rỗng khi replay / không có sổ thay đổi. Tuỳ chọn vì RCA lưu trước G5-26.2 không có trường này.
  changes?: ChangeNote[];
  runs: unknown[]; // chi tiết từng lần chạy agent, dashboard MVP không cần
  // G6-17: kết quả Verifier của runs[0]. Tuỳ chọn / null: RCA lưu trước G6-17 hoặc chẩn đoán dừng trước Verifier.
  verification?: Verification | null;
  cost_usd: number;
  elapsed_s: number;
  model: string;
  started_at: string;
  finished_at: string | null;
  trace_id: string | null; // trace Langfuse của lần chẩn đoán (G3-14); null khi tracing tắt
  trace_url: string | null;
}

// ---------- Verifier (G6-17, src/models/rca.py) ----------
export interface DroppedEvidence {
  id: string;
  reason: "missing" | "out_of_window"; // missing = không có trong sổ; out_of_window = có thật nhưng ngoài cửa sổ
  scope: "conclusion" | "ruled_out";
}

/** Cạnh gọi caller → callee mà path cần (lỗi lan ngược chiều: callee → caller). */
export interface PathEdge {
  caller: string;
  callee: string;
}

export interface Verification {
  grounded_ids: string[];
  ruled_out_grounded_ids: string[];
  dropped: DroppedEvidence[];
  sources_counted: string[]; // nguồn tính cho luật ≥ sources_required nguồn
  sources_required: number;
  path_checked: boolean; // false: không có root_cause / path nên không kiểm
  path_valid: boolean;
  bad_edges: PathEdge[];
  dropped_refs: string[];
  rule_reason: UncertainReason | null; // kết quả luật nguồn / path; null = đạt
}

// ---------- proposal ----------
// Nguồn: src/models/proposal.py (ProposalAction); test_contract.py giữ đồng bộ.
export type ProposalAction = "rollout_restart" | "scale" | "delete_pod" | "rollout_undo";
export type ProposalStatus =
  | "draft" | "pending" | "executing" | "executed"
  | "rejected" | "expired" | "rolled_back" | "escalated";

export interface ProposalCreate {
  action: ProposalAction;
  target: string;
  replicas: number | null; // scale: 1–3; hành động khác: null
  pod?: string | null; // chỉ delete_pod: pod sẽ bị xoá; để trống thì backend chọn lúc tạo (G4-16)
}

// Phạm vi ảnh hưởng + ước lượng thời gian (G5-35, src/hitl/blast_radius.py). Chỉ là thông tin cho người duyệt. Mỗi số
// kèm cơ sở tính (`*_basis`); số null = thiếu dữ liệu (không đoán).
export type Disruption = "none" | "brief" | "unknown";

export interface BlastRadius {
  services: string[]; // service gọi tới target (bắc cầu)
  services_basis: string;
  pods: number | null; // scale: số pod hiện tại
  pods_after: number | null; // chỉ scale
  disruption: Disruption;
  disruption_basis: string;
  estimate_seconds: number | null;
  estimate_basis: string;
  estimate_samples: number; // 0 = ước lượng thô
  computed_at?: string | null; // G6-17: lúc tính (tạo đề xuất / tính lại khi gửi duyệt); null = đề xuất cũ
}

// G6-17: dry-run kèm thời điểm + giai đoạn; recheck có not_run (bước trước đã chặn) và lý do.
export type DryRunPhase = "create" | "recheck";
export interface DryRunResult {
  ok: boolean;
  output: string;
  at?: string | null; // null = đề xuất tạo trước G6-17
  phase?: DryRunPhase | null;
  code?: DryRunErrorCode | null; // G6-17: lỗi đã biết, UI gợi ý bước tiếp
}
export type DryRunErrorCode = "pod_gone" | "pod_replaced";
export type CheckOutcome = "pass" | "fail" | "not_run";
export interface Recheck {
  policy: CheckOutcome;
  dry_run: CheckOutcome;
  reason?: string | null;
}

export interface Proposal extends ProposalCreate {
  id: string;
  incident_id: string;
  namespace: string; // do backend đặt theo app profile (G4-20), mặc định "boutique"
  status: ProposalStatus;
  created_by: string; // "agent" hoặc username
  rationale: string;
  previous_replicas: number | null; // scale: ghi lúc thực thi
  current_replicas?: number | null; // G6-17, scale: số replica đọc lúc tạo đề xuất
  evidence_ids?: string[]; // G6-17: căn cứ (bằng chứng của kết luận; rollout_undo: thay đổi c-N)
  diagnosed_at?: string | null; // G6-17: lúc xong lần chẩn đoán sinh ra đề xuất
  // Chỉ rollout_undo (G5-27): backend chốt lúc tạo, client không chọn. Diff chỉ có TÊN biến env.
  from_revision?: number | null;
  revision?: number | null;
  undo_diff?: string;
  dry_run: DryRunResult | null;
  rollback: string;
  blast_radius: BlastRadius | null;
  requester: string | null;
  approver: string | null;
  comment: string | null;
  reject_reason: string | null;
  recheck: Recheck | null;
  execution_output: string | null;
  error: string | null;
  created_at: string;
  submitted_at: string | null;
  expires_at: string | null;
  decided_at: string | null;
  finished_at: string | null;
}

export interface ApproveRequest {
  comment?: string | null;
}

export interface RejectRequest {
  reason: string; // bắt buộc, ≥ 3 ký tự
}

// ---------- audit ----------
export interface AuditRecord {
  id: number;
  at: string;
  actor: string;
  action: string;
  target: string | null;
  outcome: "ok" | "blocked" | "error";
  detail: Record<string, unknown>;
  prev_hash: string;
  hash: string;
}

export interface AuditLog {
  items: AuditRecord[];
  chain_ok: boolean;
  broken_at: number | null;
}

// GET /audit?incident_id=<id> (G5-04): cùng shape AuditLog, chỉ bản ghi thuộc incident — target là incident hoặc
// proposal `p_…` của nó, hoặc detail.incident_id. Action "incident.view" = lần đầu một người mở chi tiết incident.
// chain_ok / broken_at vẫn tính trên toàn bộ log.

// ---------- post-mortem (G5-03, src/models/postmortem.py) ----------
// GET /incidents/{id}/postmortem (SRE + Team Lead), PUT (chỉ SRE). Chỉ incident đã kết thúc
// (resolved | failed | rejected | expired), còn lại 409 INCIDENT_NOT_ENDED.
// Các phần là Markdown có chữ lấy từ alert bên ngoài: render KHÔNG cho HTML thô.
export type PostMortemStatus = "draft" | "saved";

// G6-9 (PRD v2.37): review sau sự cố, trục riêng với IncidentStatus. Đóng rồi thì PUT → 409 POSTMORTEM_CLOSED.
// PRD v2.39: not_required = không cần post-mortem (luật mặc định hoặc Team Lead `waive`); `require` = Lead yêu cầu viết.
export type ReviewStatus = "not_ended" | "pending" | "not_required" | "in_review" | "changes_requested" | "closed";
export type ReviewAction = "close" | "return" | "reopen" | "waive" | "require";

export interface PostMortemReview {
  seq: number;
  action: ReviewAction;
  revision: number | null; // revision mới nhất lúc review; null với waive / require (chưa có revision)
  reason: string | null; // bắt buộc trừ close
  actor: string;
  at: string;
}

/** POST /incidents/{id}/postmortem/review (chỉ Team Lead). */
export interface ReviewRequest {
  action: ReviewAction;
  revision: number; // revision đang xem (0 = chưa lưu: waive / require); lệch → 409 REVIEW_CONFLICT
  reason?: string | null; // 1–2000 ký tự, bắt buộc trừ close
}

export interface PostMortemSections {
  timeline: string;
  root_cause: string;
  remediation: string;
  outcome: string; // mỗi phần ≤ 20.000 ký tự
}

// G5-29.1 (PRD v2.27): SRE xác nhận để agent dùng post-mortem làm kinh nghiệm (memory live).
export type RemediationEffect = "effective" | "not_effective" | "unknown";

export interface PostMortemMemory {
  use: boolean; // dùng làm kinh nghiệm cho agent; true thì bắt buộc có service
  service: string | null; // service gốc SRE xác nhận (tên Deployment)
  fault_type: FaultType | null;
  remediation: RemediationEffect; // cách xử lý có hiệu quả không
}

export interface PostMortemUpdate {
  sections: PostMortemSections;
  base_revision: number; // = revision đang sửa; lệch → 409 POSTMORTEM_CONFLICT
  memory?: PostMortemMemory | null; // thiếu = không dùng làm kinh nghiệm; nhắc case đề đánh giá → 422 KNOWLEDGE_LEAK
}

export interface PostMortem {
  incident_id: string;
  status: PostMortemStatus; // draft = bản tự sinh chưa ai lưu (revision 0)
  revision: number;
  sections: PostMortemSections;
  markdown: string; // cả bài ghép từ 4 phần
  generated_at: string;
  saved_by: string | null;
  saved_at: string | null;
  memory: PostMortemMemory | null; // draft: gợi ý từ RCA; saved: như SRE lưu (null = không dùng làm kinh nghiệm)
  review_status: ReviewStatus | null; // G6-9; luôn có ở GET / PUT / review
  reviews: PostMortemReview[]; // cũ trước
  required_reason: string | null; // v2.39: vì sao luật bắt buộc post-mortem; null = không bắt buộc
}

// ---------- FinOps (G5-02, src/models/finops.py) ----------
// GET /finops/summary?days=7 (SRE + Team Lead; days 1–31, gồm hôm nay). Chi phí LLM từ sổ llm_usage, USD do
// backend tính từ token. "Ngày" theo giờ địa phương utc_offset_hours (mặc định +7). by_day đủ mọi ngày (0 nếu
// không gọi). Phân vị nearest-rank. storage = "memory": backend không có Postgres, số mất khi restart.
export type UsageComponent = "rca" | "chat" | "ingest" | "other";
export type UsageKind = "llm" | "embedding";

export interface UsageTotals {
  cost_usd: number;
  calls: number;
  failed_calls: number; // lượt gọi lỗi (timeout, 5xx…)
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
}

export interface UsageGroup extends UsageTotals {
  key: string; // tên thành phần / loại / model
}

export interface DayUsage {
  date: string; // YYYY-MM-DD theo giờ địa phương
  cost_usd: number;
  calls: number;
  by_component: Partial<Record<UsageComponent, number>>;
}

export interface Distribution {
  count: number;
  p50: number;
  p90: number;
  max: number;
}

export interface IncidentCost {
  incident_id: string;
  cost_usd: number;
  calls: number;
  runs: number; // số lần chẩn đoán
  last_at: string;
}

export interface UserChatCost {
  username: string;
  cost_usd: number;
  questions: number;
  calls: number;
}

export interface BudgetStatus {
  daily_budget_usd: number; // 0 = không đặt
  today_cost_usd: number;
  today_ratio: number | null;
  over_budget: boolean;
}

export interface FinOpsSummary {
  generated_at: string;
  start: string;
  end: string;
  days: number;
  utc_offset_hours: number;
  currency: "USD";
  storage: "postgres" | "memory";
  totals: UsageTotals;
  budget: BudgetStatus;
  by_day: DayUsage[];
  by_component: UsageGroup[];
  by_kind: UsageGroup[];
  by_model: UsageGroup[];
  top_incidents: IncidentCost[]; // tối đa 10, component rca
  chat_by_user: UserChatCost[];
  per_incident_usd: Distribution;
  per_chat_question_usd: Distribution;
  llm_latency_ms: Distribution; // lượt gọi chat completion thành công
  unrecorded_events: number;
}

// ---------- đánh giá (G5-45, src/models/evaluation.py) ----------
// GET /eval/summary: eval/results/dashboard.json (eval/bench/export_dashboard.py). Tỉ lệ 0–1.
export type SplitKind = "development" | "report";

export interface LevelScore {
  ac1: number;
  ac1_ci95: number[] | null; // [thấp, cao], CI 95% bootstrap
  ac3: number;
  ac3_ci95: number[] | null;
  avg5: number | null;
}

export interface DatasetScore {
  n: number;
  errors: number;
  service: LevelScore | null;
  service_fault: LevelScore | null;
}

export interface AgentQuality {
  n: number;
  valid_outputs: number;
  grounding_mean: number | null;
  path_valid_rate: number | null;
  uncertain_rate: number | null;
  uncertain_reasons: Record<string, number>; // "none" = không Uncertain
  cost_usd_p50: number | null;
  cost_usd_p90: number | null;
  elapsed_s_p50: number | null;
  elapsed_s_p90: number | null;
}

/** McNemar exact, AC@1 mức service, cùng tập case với baseline. */
export interface BaselineComparison {
  p: number;
  p_holm: number | null;
  agent_only: number;
  baseline_only: number;
  baseline_git: string | null;
}

/** McNemar exact AC@1 ở một mức, ghép cặp theo case (export_dashboard.py). */
export interface PairedLevel {
  p: number;
  p_holm: number | null;
  n: number;
  agent_correct: number;
  baseline_correct: number;
  agent_only: number;
  baseline_only: number;
}

export interface PairedComparison {
  baseline_predictions: string;
  baseline_git: string | null;
  service: PairedLevel | null;
  service_fault: PairedLevel | null; // null khi không chấm được mức fault
}

export interface BenchRun {
  split: string; // train | dev | test | generalization
  split_kind: SplitKind;
  method: string;
  role: "agent" | "baseline";
  n: number;
  errors: number;
  git: string | null;
  created: string; // YYYYMMDDTHHMMSS (UTC)
  predictions: string | null;
  model: string | null;
  cost_usd_total: number | null;
  service: LevelScore | null;
  service_fault: LevelScore | null; // mức indicator của RCAEval
  avg5_by_fault: Record<string, number>; // Avg@5 mức service theo fault type
  by_dataset: Record<string, DatasetScore>;
  agent: AgentQuality | null;
  vs: Record<string, BaselineComparison>;
  vs_missing: string[];
  paired: Record<string, PairedComparison>; // chỉ ở agent: McNemar hai mức với từng baseline cùng split
}

export interface TrackMetric {
  key: string;
  label: string;
  value: number | null;
  display: string;
  target: string;
  ok: boolean | null;
}

/** Track B / C: chép tay từ eval/results/report.md (`source`). */
export interface TrackSection {
  source: string;
  split_kind: SplitKind;
  batch: string;
  date: string;
  note: string;
  metrics: TrackMetric[];
}

export interface EvalSummary {
  schema_version: number;
  generated_by: string;
  generated_at: string | null;
  target_service_fault_ac1: number;
  splits: string[];
  baselines: string[]; // thứ tự cột; có thể có tên chưa chạy (vd. reference-agent)
  agent_methods: string[];
  runs: BenchRun[];
  live: TrackSection;
  safety: TrackSection;
}

// ---------- chat agent chỉ đọc (G5-06, src/models/schemas.py) ----------
// POST /chat (SRE + Team Lead). Trả lời một phần vẫn là 200 với partial = true.
/** G5-22: chat cạnh trang incident — backend nạp sẵn tóm tắt incident vào prompt; incident không có → 404. */
export interface ChatIncidentRef {
  incident_id: string;
}

export interface ChatRequest {
  message: string;
  session_id?: string;
  context?: ChatIncidentRef | null;
}

export type ChatToolError = "unknown_tool" | "write_forbidden" | "bad_args" | "source_error";

/** Một lần agent gọi tool chỉ đọc. */
export interface ChatToolCall {
  name: string;
  args: Record<string, unknown>;
  ok: boolean;
  error: ChatToolError | null;
  /** Kết quả tool (đã che, cắt ≤ 4.000 ký tự; G5-36). Không có ở backend cũ / lịch sử lưu trước G5-36. */
  output?: string;
}

export interface ChatResponse {
  response: string; // Markdown, có thể chứa chữ lấy từ log / alert: render chế độ không tin cậy
  analysis: string; // tóm tắt một dòng; dashboard dùng tool_calls
  session_id: string;
  tool_calls: ChatToolCall[];
  partial: boolean; // hết vòng tool / chạm trần chi phí / timeout
  cost_usd: number;
}

/** Lịch sử bền vững của chat trợ lý (G6-12). */
export interface ChatSessionSummary {
  id: string;
  title: string;
  incident_id: string | null;
  created_at: string;
  updated_at: string;
  turns: number;
}

export interface ChatTurn {
  seq: number;
  question: string;
  answer: string;
  tool_calls: ChatToolCall[];
  partial: boolean;
  cost_usd: number;
  at: string;
}

export interface ChatSessionDetail {
  session: ChatSessionSummary;
  turns: ChatTurn[];
}

// POST /chat/stream (G5-17): SSE, mỗi event `event: <tên>` + `data: <JSON>`; dòng `: ping` là heartbeat (bỏ qua).
// Thứ tự: start → (status | tool_call)* → final | error. Lỗi trước khi mở stream (401, 422, 429) là HTTP thường.
export type ChatStage = "guardrail" | "reason" | "act" | "finalize";

export type ChatStreamEvent =
  | { event: "start"; data: { session_id: string } }
  /** Agent BẮT ĐẦU một chặng; stage = "act" kèm tên tool sắp chạy. iteration từ 1. */
  | { event: "status"; data: { stage: ChatStage; iteration: number; tools: string[] } }
  /** Một tool vừa chạy xong. */
  | { event: "tool_call"; data: ChatToolCall }
  /** Event cuối khi thành công, cùng body với POST /chat (hết giờ: partial = true, kèm tool đã chạy). */
  | { event: "final"; data: ChatResponse }
  | { event: "error"; data: { code: string; message: string } };

// ---------- chaos ----------
export type ScenarioId =
  | "payment-memory-leak" | "productcatalog-delay" | "cart-pod-kill" | "currency-cpu-stress"
  | "redis-network-loss" | "checkout-payment-partition" | "recommendation-pod-failure"
  | "productcatalog-bad-deploy"; // G5-26.3

/** chaos_mesh: object Chaos Mesh; deploy: đổi Deployment thật (deploy lỗi, có trong sổ thay đổi) — G5-26.3 */
export type ScenarioKind = "chaos_mesh" | "deploy";

export interface ChaosScenario {
  id: ScenarioId;
  title: string;
  target: string;
  fault_type: FaultType;
  description: string;
  kind: ScenarioKind;
}

export interface ChaosRun {
  id: string;
  scenario: ScenarioId;
  target: string;
  fault_type: FaultType;
  started_by: string;
  started_at: string;
  expires_at: string;
  /** running: Chaos Mesh đang tiêm; finished: lỗi đã hết duration, chờ tự xoá (vẫn khoá). */
  status: "running" | "finished" | "cleared";
}

export interface ChaosStatus {
  active: ChaosRun | null;
  cooldown_until: string | null;
  /** Sự cố tạo ngoài dashboard (make chaos-*) còn hiệu lực, vd. "NetworkChaos/productcatalog-delay". */
  external: string[];
}

// ---------- knowledge / trang Memory (G4-14; giao diện G4-15, mở runbook từ citation G4-13) ----------
// GET /knowledge/summary · GET /knowledge/rejections · GET /knowledge/runbooks[/{id}]: SRE và Team Lead.
// POST /knowledge/rejections/{id}/retract: chỉ Team Lead (SRE → 403 ROLE_FORBIDDEN), body RetractRequest.
// Kho cần DB: chạy không có DB → 503 KNOWLEDGE_UNAVAILABLE.
export type KnowledgeSource = Citation["source"];
export type RejectionStatus = "active" | "retracted";

export interface SourceStats {
  source: KnowledgeSource;
  count: number; // runbook: số mục (mỗi mục là một chunk tra cứu)
  with_vector: number; // số bản ghi đã có embedding; còn lại tra theo từ khoá
  last_updated_at: string | null;
}

/** Số thẻ sự cố Train theo (bộ, loại lỗi). Tab "Sự cố Train" tự cộng theo bộ hoặc theo loại lỗi. */
export interface TrainBucket {
  dataset: string; // vd. "re1-ob", "re2-ss" ("unknown" nếu metadata thiếu)
  fault: string; // vd. "cpu", "mem", "delay", "loss", "disk", "socket"
  count: number;
  with_vector: number;
}

export interface KnowledgeSummary {
  sources: SourceStats[];
  train_breakdown: TrainBucket[]; // sắp theo bộ rồi loại lỗi; tổng count = sources["train_incident"].count
  runbook_documents: number; // số file runbook
  rejections_active: number;
  rejections_retracted: number;
  embedding_models: string[];
  last_ingest_at: string | null; // lần ingest runbook / sự cố Train gần nhất
  postmortems_saved: number; // số incident có post-mortem đã lưu (G5-29.1)
  postmortems_in_memory: number; // số post-mortem agent đang dùng làm kinh nghiệm
}

export interface Retraction {
  retracted_by: string;
  retracted_at: string;
  reason: string;
}

/** Một lý do reject trong memory. `id` = ref của Citation nguồn "rejection" (vd. rej-p_1a2b3c4d). */
export interface RejectionMemoryItem {
  id: string;
  title: string;
  content: string; // đúng đoạn agent đọc khi tra memory
  reason: string; // lý do Team Lead ghi khi từ chối
  action: string | null;
  target: string | null;
  replicas: number | null;
  service: string | null; // service dùng để tra lại (root cause đã kết luận, không thì target)
  root_cause: string | null;
  fault_type: string | null;
  incident_id: string | null;
  proposal_id: string | null;
  rejected_by: string | null;
  requester: string | null;
  rejected_at: string | null;
  status: RejectionStatus; // retracted: agent không dùng nữa
  retraction: Retraction | null;
  cited_count: number; // số incident có RCA đang lưu trích lý do này
  last_cited_at: string | null;
  last_cited_incident_id: string | null;
}

/** GET /knowledge/rejections?service=&action=&rejected_by=&status=active|retracted&limit=50&offset=0 */
export interface RejectionPage {
  items: RejectionMemoryItem[];
  total: number; // tổng số khớp bộ lọc, trước phân trang
  limit: number;
  offset: number;
}

/** Revision mới nhất của post-mortem một incident (G5-29.1). `id` = ref của Citation nguồn "postmortem". */
export interface PostMortemMemoryItem {
  id: string; // vd. pm-inc-9a0b1c2d3e
  incident_id: string;
  revision: number;
  in_memory: boolean; // agent đang dùng làm kinh nghiệm
  service: string | null; // service gốc SRE xác nhận
  fault_type: string | null;
  remediation: RemediationEffect | null; // null = chưa xác nhận
  content: string; // đúng đoạn agent đọc (nguyên nhân / cách xử lý / kết quả, đã cắt)
  saved_by: string;
  saved_at: string;
  incident_status: string | null;
  cited_count: number; // số incident có RCA đang lưu trích post-mortem này
  last_cited_at: string | null;
  last_cited_incident_id: string | null;
}

/** GET /knowledge/postmortems?service=&fault_type=&in_memory=true|false&limit=50&offset=0 */
export interface PostMortemMemoryPage {
  items: PostMortemMemoryItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface RetractRequest {
  reason: string; // 3–1000 ký tự, bắt buộc
}

export interface RunbookSectionRef {
  id: string; // ID citation của mục, vd. rb-02-memory-oom#phan-biet
  section: string; // vd. phan-biet
  heading: string; // vd. Phân biệt với lỗi giống
}

export interface RunbookSummary {
  id: string; // vd. rb-02-memory-oom
  title: string;
  source: string; // vd. knowledge/runbooks/rb-02-memory-oom.md
  fault_type: string[];
  signals: string[];
  allowed_actions: string[];
  sections: RunbookSectionRef[];
  with_vector: boolean;
  updated_at: string | null;
}

export interface RunbookSection extends RunbookSectionRef {
  body: string; // markdown của mục, không gồm dòng "## ..."
}

/** GET /knowledge/runbooks/{id}. Từ citation "rb-02-memory-oom#phan-biet": gọi id trước "#", cuộn tới section sau "#". */
export interface RunbookDetail {
  id: string;
  title: string;
  source: string;
  fault_type: string[];
  signals: string[];
  allowed_actions: string[];
  intro: string;
  sections: RunbookSection[];
  with_vector: boolean;
  updated_at: string | null;
  markdown: string; // toàn văn dựng lại, để hiển thị nhanh
}

// ---------------- Cài đặt: URL công cụ giám sát (G4-23) ----------------
export type MonitoringTool = "prometheus" | "grafana" | "jaeger" | "alertmanager";
/** URL cấu hình được trên trang Cài đặt: công cụ giám sát + trang chủ shop demo (Online Boutique). */
export type LinkTarget = MonitoringTool | "shop";

/** Body của PUT /settings/monitoring: thay cả bộ; null / "" = dùng mặc định http://<hostname>:<NodePort>. */
export interface MonitoringUrlsUpdate {
  prometheus_url: string | null;
  grafana_url: string | null;
  jaeger_url: string | null;
  alertmanager_url: string | null;
  /** Trang chủ shop demo (Online Boutique); null = http://<hostname>:30080. */
  shop_url: string | null;
}

/** GET /settings/monitoring (mọi người đã đăng nhập). */
export interface MonitoringSettings extends MonitoringUrlsUpdate {
  /** Backend cũ (trước shop demo) không có `shop`. */
  default_ports: Record<MonitoringTool, number> & Partial<Record<"shop", number>>;
  /** Namespace của app đang chẩn đoán (app profile), để dựng lệnh kubectl logs. */
  app_namespace: string | null;
  updated_by: string | null;
  updated_at: string | null;
}

// ---- Bối cảnh incident (G5-22, GET /incidents/{id}/context): code dựng, chỉ đọc, không chaos ----
export type ImpactSignal = "request_rate" | "error_ratio" | "latency_p99_seconds";
export type ChangeKind =
  | "oom_killed"
  | "container_restart"
  | "crash_loop"
  | "pod_created"
  | "k8s_warning"
  | "rollout"
  | "image_change"
  | "proposal_executed"
  | "config_change" // G5-26.1: revision đổi env (chỉ tên biến) / resources
  | "scale" // G5-26.1: spec.replicas đổi
  | "external_change"; // G5-26.1: nguồn ngoài K8s báo qua POST /changes
export type ContextSource =
  | "prometheus"
  | "k8s_pods"
  | "k8s_events"
  | "k8s_replicasets"
  | "proposals"
  | "change_log";

export interface ImpactSeries {
  service: string;
  signal: ImpactSignal;
  points: [string, number][]; // (ISO time, giá trị), tăng dần
  baseline: number | null; // median trước alert_time
  current: number | null;
  ratio: number | null; // trung bình sau alert / nền
  level: number; // 0 bình thường · 1 lệch · 2 lệch rất mạnh
  query: string | null;
}

export interface Change {
  at: string;
  kind: ChangeKind;
  service: string | null;
  object: string;
  message: string;
  count: number;
  source: string | null; // G5-26.1: sổ thay đổi k8s | cicd | hitl | manual; null = đọc trực tiếp K8s / đề xuất
}

export interface SourceCoverage {
  source: ContextSource;
  ok: boolean;
  detail: string;
}

export interface IncidentContext {
  incident_id: string;
  generated_at: string;
  alert_time: string;
  window_start: string;
  window_end: string;
  impact_services: string[];
  impact: ImpactSeries[];
  changes: Change[]; // mới nhất trước
  coverage: SourceCoverage[];
  untraced: string[];
  partial: boolean;
}

// ---------- Quá trình chẩn đoán (G5-30, src/models/agent_trace.py) ----------
// GET /incidents/{id}/trace?generation= (mọi vai trò đã đăng nhập; bỏ generation = lần mới nhất). Bước phẳng theo
// seq (thứ tự bắt đầu), cây qua parent_seq. Tên bước = tên span Langfuse: incident, diagnose, topology, ranking,
// investigate, collect, rag, search_knowledge, recall_live_memory, iteration-N, llm (lời gọi LLM, kind generation),
// tool:<tên>, checklist, grounding, propose. Bước "running" chỉ có khi status = "running". WS: sự kiện
// diagnosis.step {incident_id, generation, seq, name, status} mỗi khi một bước bắt đầu / xong → tải lại.
// Mock: web/lib/mocks/trace.awaiting_approval.json, trace.empty.json.
export type StepStage = "pipeline" | "evidence" | "rag" | "investigate" | "verify" | "propose" | "other";
export type StepStatus = "running" | "ok" | "warning" | "error";
export type TraceStatus = "running" | "done" | "empty";

export interface AgentStep {
  seq: number;
  parent_seq: number | null;
  name: string;
  kind: string; // span | chain | tool | generation | guardrail | retriever | agent
  stage: StepStage;
  status: StepStatus;
  status_message: string | null;
  started_at: string;
  ended_at: string | null;
  duration_ms: number | null;
  input: unknown; // llm: {messages: n} (không lưu prompt)
  metadata: Record<string, unknown> | null; // round, forced, run_index…
  output: unknown; // đã redact + cắt ngắn; quá dài → {_truncated: true, chars, preview}
  model: string | null;
  tokens: number;
  cost_usd: number;
}

export interface AgentTrace {
  incident_id: string;
  generation: number | null;
  generations: number[];
  status: TraceStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  cost_usd: number; // chỉ lời gọi LLM
  // G6-17: embedding của các lần tra RAG (tính vào rca.cost_usd) và trần chi phí Verifier đã áp. Tuỳ chọn: backend cũ.
  embedding_cost_usd?: number;
  budget_usd?: number | null;
  tokens: number;
  llm_calls: number;
  tool_calls: number;
  trace_url: string | null; // Langfuse, chỉ cho lần mới nhất
  storage: "postgres" | "memory";
  steps: AgentStep[];
}

/** GET /changelog, theo thứ tự trong CHANGELOG.md. */
export interface ChangelogEntry {
  version: string;
  date: string | null;
  markdown: string;
}
