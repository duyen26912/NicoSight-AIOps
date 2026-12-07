// Tiến trình incident (G5-33): 5 bước Phát hiện → Chẩn đoán → Đề xuất → Duyệt → Khắc phục (+ G6-10: Post-mortem /
// Review sau khi kết thúc), dựng từ dữ liệu có thật
// (status, timeline, rca, proposals). Thuần, không UI — có unit test. Không đoán: thiếu mốc thời gian thì để null.
//
// Ánh xạ trạng thái (PRD Hình 2 + src/hitl/proposals.py):
//   - chưa có rca, status new / diagnosing         → Chẩn đoán đang chạy
//   - rca uncertain / không có root_cause           → Chẩn đoán "cần SRE" (luồng vẫn đi tiếp nếu SRE tự tạo đề xuất)
//   - rca.no_action, chưa có đề xuất               → Đề xuất "không có thao tác an toàn"
//   - rca.mode = replay                             → dừng sau kết luận (replay không đề xuất / thực thi)
//   - đề xuất draft / expired                       → Duyệt: chờ gửi duyệt / hết hạn
//   - pending                                       → Duyệt: chờ Team Lead (đếm ngược ở UI theo expires_at)
//   - rejected                                      → Duyệt: bị từ chối (lý do)
//   - executing / executed / rolled_back / escalated → Khắc phục: đang chạy / xong / rollback / chuyển người
//   - incident resolved: bước còn lại chưa làm → "bỏ qua" (alert tự hết, không cần thao tác)
//   - G6-15: đề xuất do người tạo khi AI không gợi ý đúng thao tác đó (no_action / uncertain / gợi ý khác / chưa có
//     gợi ý) → Đề xuất = "override" (hổ phách), ghi cả kết luận của AI lẫn việc người làm; badge "Đã xử lý · SRE tự đề xuất".
//   - G6-10: bước thứ 6 "Post-mortem / Review" sau khi incident kết thúc, theo `review_status` của backend (G6-9):
//     pending / changes_requested → cần SRE · in_review → chờ Team Lead · closed / not_required (v2.39) → xong. Bước này KHÔNG tính vào
//     `focus` / `outcome` (việc sau sự cố, không đổi badge xử lý và bước hiện tại của luồng chính).
import { actionSentence } from "@/components/incident-display";
import type { FaultType, ImpactSeries, IncidentContext, IncidentDetail, Proposal, Recommendation } from "@/lib/types";

import { formatSignal, SIGNAL_LABEL } from "./overview";
import { reviewStatusOf } from "./postmortem";
import { primaryProposals } from "./proposal-select";

export type ProgressStepKey = "detect" | "diagnose" | "propose" | "approve" | "remediate" | "review";

/**
 * done: xong · current: đang ở bước này (máy hoặc người đang làm) · attention: dừng, cần SRE · failed: thất bại /
 * bị từ chối · todo: chưa tới · skipped: không cần nữa (incident đã xử lý, hoặc replay) · override: người làm thay AI
 * (G6-15: SRE tự đề xuất thao tác AI không gợi ý).
 */
export type ProgressStepState = "done" | "current" | "attention" | "failed" | "todo" | "skipped" | "override";

export interface ProgressStep {
  key: ProgressStepKey;
  label: string;
  state: ProgressStepState;
  /** Mốc thời gian của bước (ISO), null khi chưa tới hoặc backend không ghi. */
  at: string | null;
  /** Một dòng phụ bằng lời thường; null nếu không có gì đáng nói. */
  note: string | null;
  /** G6-15: kết luận của AI khi người làm thay (dòng phụ thứ hai, đứng trước `note`); null nếu không có. */
  ai: string | null;
}

/** Tổng thể: badge trên card tiến trình. */
export type ProgressOutcome = "active" | "needs_human" | "failed" | "resolved";

export interface IncidentProgress {
  steps: ProgressStep[];
  /** Bước đang được chú ý (current / attention / failed đầu tiên); null khi mọi bước đã xong / bỏ qua. */
  focus: ProgressStepKey | null;
  outcome: ProgressOutcome;
  /** Đề xuất chính (đang hoạt động, không có thì mới nhất) — card bên phải dùng. */
  proposal: Proposal | null;
  /** G6-15: đề xuất chính do người tạo, không theo gợi ý của AI (xem `humanOverride`). Header hiện thêm badge thứ hai. */
  override: boolean;
}

export const STEP_LABEL: Record<ProgressStepKey, string> = {
  detect: "Phát hiện",
  diagnose: "Chẩn đoán",
  propose: "Đề xuất",
  approve: "Duyệt",
  remediate: "Khắc phục",
  review: "Post-mortem / Review",
};

export const OUTCOME_LABEL: Record<ProgressOutcome, string> = {
  active: "Đang xử lý",
  needs_human: "Cần SRE",
  failed: "Cần người xử lý",
  resolved: "Đã xử lý",
};

/** Chú giải trạng thái bước (tooltip + screen reader). */
export const STATE_LABEL: Record<ProgressStepState, string> = {
  done: "đã xong",
  current: "đang thực hiện",
  attention: "cần SRE",
  failed: "không thành công",
  todo: "chưa tới",
  skipped: "bỏ qua",
  override: "SRE làm thay AI",
};

/** Kiểu lỗi bằng lời thường (nhãn kỹ thuật `FAULT_TYPE_LABEL` vẫn dùng ở tab chi tiết). */
export const FAULT_PLAIN: Record<FaultType, string> = {
  cpu: "quá tải CPU",
  mem: "rò rỉ / thiếu bộ nhớ",
  disk: "đĩa đầy hoặc chậm",
  delay: "mạng bị trễ",
  loss: "mạng mất gói",
  socket: "cạn kết nối",
  pod_failure: "pod bị hỏng",
  code: "lỗi mã nguồn",
};

const lastAt = (incident: IncidentDetail, kind: string): string | null => {
  let best: string | null = null;
  for (const e of incident.timeline) if (e.kind === kind && (!best || Date.parse(e.at) >= Date.parse(best))) best = e.at;
  return best;
};

const step = (key: ProgressStepKey, state: ProgressStepState, at: string | null = null, note: string | null = null): ProgressStep => ({
  key,
  label: STEP_LABEL[key],
  state,
  at,
  note,
  ai: null,
});

const sameAction = (r: Recommendation, p: Proposal) =>
  r.action === p.action && r.target === p.target && (r.action !== "scale" || r.replicas === p.replicas);

/**
 * G6-15: kết luận của AI về bước Đề xuất, khi đề xuất `p` do người tạo mà KHÔNG trùng gợi ý của AI; null nếu agent tạo
 * hoặc người tạo đúng thao tác AI gợi ý (cùng action / target / replicas — coi như theo AI, chỉ ghi "<user> tạo").
 */
export function humanOverride(incident: IncidentDetail, p: Proposal | null): string | null {
  if (!p || p.created_by === "agent") return null;
  const rca = incident.rca;
  if (!rca) return "AI chưa có kết quả chẩn đoán";
  if (rca.confidence === "uncertain" || !rca.root_cause) return "AI chưa kết luận (chưa đủ bằng chứng)";
  if (rca.recommendation) return sameAction(rca.recommendation, p) ? null : `AI gợi ý: ${actionSentence({ ...rca.recommendation, previous_replicas: null, revision: rca.recommendation.expected_revision })}`;
  if (rca.no_action) return `AI: không có thao tác an toàn${rca.no_action.handoff ? ` · chuyển cho ${rca.no_action.handoff}` : ""}`;
  return "AI không gợi ý thao tác";
}

/** Mốc mới nhất trong các kind cho trước (timeline của incident). */
const lastOf = (incident: IncidentDetail, kinds: string[]): string | null =>
  kinds.map((k) => lastAt(incident, k)).reduce<string | null>((a, b) => (!a ? b : !b ? a : Date.parse(b) >= Date.parse(a) ? b : a), null);

/** G6-10: bước Post-mortem / Review, đọc `review_status` backend tính (không tự suy ra từ timeline). */
export function reviewStep(incident: IncidentDetail): ProgressStep {
  const status = reviewStatusOf(incident);
  const saved = lastAt(incident, "postmortem_saved");
  switch (status) {
    case "not_ended":
      return step("review", "todo");
    case "pending":
      return step("review", "attention", lastAt(incident, "review_required"), "Cần post-mortem · chờ SRE viết và lưu");
    case "not_required": {
      const waived = lastAt(incident, "review_waived");
      return step("review", "done", waived, waived ? "Team Lead đóng, không cần post-mortem" : "Không cần post-mortem");
    }
    case "in_review": {
      const reopened = lastAt(incident, "review_reopened");
      const at = lastOf(incident, ["postmortem_saved", "review_reopened"]);
      return step("review", "current", at, reopened && at === reopened ? "Team Lead mở lại · chờ review" : "SRE đã lưu · chờ Team Lead review");
    }
    case "changes_requested":
      return step("review", "attention", lastAt(incident, "review_returned"), "Team Lead trả lại · SRE sửa và lưu lại");
    case "closed":
      return step("review", "done", lastAt(incident, "review_closed") ?? saved, "Team Lead đã duyệt & đóng post-mortem");
    default:
      return step("review", "todo", null, "Chưa có trạng thái review");
  }
}

export function incidentProgress(incident: IncidentDetail): IncidentProgress {
  const rca = incident.rca;
  const p = primaryProposals(incident)[0] ?? null;
  const resolved = incident.status === "resolved";
  const replay = rca?.mode === "replay";
  const n = incident.alert_ids.length;

  // 1. Phát hiện
  const detect = step("detect", "done", incident.opened_at, n > 1 ? `Gom ${n} alert thành 1 incident` : "1 alert");

  // 2. Chẩn đoán
  let diagnose: ProgressStep;
  const diagnosedAt = rca?.finished_at ?? lastAt(incident, "rca_completed") ?? lastAt(incident, "diagnosis_finished");
  const uncertain = !!rca && (rca.confidence === "uncertain" || !rca.root_cause);
  if (rca && !uncertain) {
    const fault = rca.fault_type ? ` · ${FAULT_PLAIN[rca.fault_type]}` : "";
    diagnose = step("diagnose", "done", diagnosedAt, `${rca.root_cause}${fault}`);
  } else if (rca) {
    // SRE đã tự đề xuất / incident đã xong → không còn chặn luồng, nhưng vẫn ghi là AI chưa kết luận.
    diagnose = step("diagnose", p || resolved ? "done" : "attention", diagnosedAt, "Chưa đủ bằng chứng để kết luận");
  } else if (incident.status === "new" || incident.status === "diagnosing") {
    diagnose = step("diagnose", "current", lastAt(incident, "diagnosis_started"), "NicoSight đang chẩn đoán…");
  } else if (resolved) {
    diagnose = step("diagnose", "skipped", null, "Alert tự hết trước khi có kết luận");
  } else {
    diagnose = step("diagnose", "attention", null, "Chưa có kết quả chẩn đoán");
  }

  // 3. Đề xuất
  let propose: ProgressStep;
  const aiVerdict = humanOverride(incident, p);
  if (p && aiVerdict) {
    propose = { ...step("propose", "override", p.created_at, `→ ${p.created_by} tự đề xuất: ${actionSentence(p)}`), ai: aiVerdict };
  } else if (p) {
    propose = step("propose", "done", p.created_at, `${actionSentence(p)}${p.created_by === "agent" ? "" : ` · ${p.created_by} tạo theo gợi ý AI`}`);
  } else if (replay) {
    propose = step("propose", "skipped", null, "Replay: dừng sau kết luận");
  } else if (resolved) {
    propose = step("propose", "skipped", null, "Không cần thao tác");
  } else if (rca?.no_action && !uncertain) {
    const handoff = rca.no_action.handoff ? ` · chuyển cho ${rca.no_action.handoff}` : "";
    propose = step("propose", "attention", diagnosedAt, `Không có thao tác an toàn${handoff}`);
  } else if (rca && !uncertain) {
    propose = step("propose", "attention", null, "Chưa có đề xuất · SRE có thể tự tạo");
  } else {
    propose = step("propose", "todo");
  }

  // 4. Duyệt
  let approve: ProgressStep;
  const decided = p && (p.status === "executing" || p.status === "executed" || p.status === "rolled_back" || p.status === "escalated");
  if (!p) {
    approve = step("approve", replay || resolved ? "skipped" : "todo");
  } else if (decided) {
    approve = step("approve", "done", p.decided_at, p.approver ? `${p.approver} duyệt` : null);
  } else if (p.status === "rejected") {
    approve = step("approve", "failed", p.decided_at, `${p.approver ?? "Team Lead"} từ chối${p.reject_reason ? `: ${p.reject_reason}` : ""}`);
  } else if (resolved) {
    approve = step("approve", "skipped", null, "Incident đã tự hết, đề xuất không còn hiệu lực");
  } else if (p.status === "pending") {
    approve = step("approve", "current", p.submitted_at, `${p.requester ?? "SRE"} đã gửi · chờ Team Lead duyệt`);
  } else if (p.status === "expired") {
    approve = step("approve", "attention", p.expires_at, "Hết hạn 15 phút · SRE gửi duyệt lại");
  } else {
    approve = step("approve", "current", null, incident.commander ? `Chờ ${incident.commander} (IC) gửi duyệt` : "Chờ SRE gửi duyệt");
  }

  // 5. Khắc phục
  let remediate: ProgressStep;
  if (p?.status === "executing") {
    remediate = step("remediate", "current", p.decided_at, "Đang chạy…");
  } else if (p?.status === "executed") {
    remediate = step("remediate", "done", p.finished_at, "Thành công");
  } else if (p?.status === "rolled_back") {
    remediate = step("remediate", "failed", p.finished_at, "Thất bại · đã rollback");
  } else if (p?.status === "escalated") {
    remediate = step("remediate", "failed", p.finished_at, "Dừng ở bước kiểm tra · chuyển người xử lý");
  } else if (resolved || replay) {
    remediate = step("remediate", "skipped", resolved ? incident.resolved_at : null, resolved ? "Không cần thao tác" : null);
  } else {
    remediate = step("remediate", "todo");
  }

  const flow = [detect, diagnose, propose, approve, remediate];
  const steps = [...flow, reviewStep(incident)];
  const focusStep = flow.find((s) => s.state === "current" || s.state === "attention" || s.state === "failed") ?? null;

  let outcome: ProgressOutcome;
  if (resolved) outcome = "resolved";
  else if (incident.status === "failed" || flow.some((s) => s.state === "failed")) outcome = "failed";
  else if (flow.some((s) => s.state === "attention")) outcome = "needs_human";
  else outcome = "active";

  const override = aiVerdict !== null;
  return { steps, focus: focusStep?.key ?? null, outcome, proposal: p, override };
}

// ---------------- trước → sau (card kết quả) ----------------

export interface Recovery {
  label: string;
  peak: string;
  now: string;
  /** Đã về gần nền (≤ 1,5 × nền) chưa. */
  backToBaseline: boolean;
  /** G6-17: căn cứ của "về mức nền" — nền (median 30' trước alert), lúc đỉnh, lúc đo giá trị cuối, chuỗi gốc (link). */
  baseline: string;
  peakAt: string | null;
  nowAt: string | null;
  series: ImpactSeries;
}

/**
 * Tín hiệu người dùng thấy (lỗi, rồi latency) của service đầu vào: đỉnh sau alert → điểm cuối cửa sổ (/context; incident
 * đã đóng thì là resolved_at + 5', không phải "bây giờ"). Chỉ khi đỉnh thật sự lệch khỏi nền (≥ 1,5 ×); thiếu nền /
 * thiếu điểm thì không hiện (không đoán).
 */
export function recoveries(ctx: IncidentContext | null | undefined): Recovery[] {
  if (!ctx) return [];
  const alertMs = Date.parse(ctx.alert_time ?? "");
  const out: Recovery[] = [];
  for (const signal of ["error_ratio", "latency_p99_seconds"] as const) {
    const s: ImpactSeries | undefined = ctx.impact.find((x) => x.signal === signal && x.baseline !== null && x.current !== null);
    if (!s || s.baseline === null || s.current === null) continue;
    const after = s.points.filter(([t]) => !Number.isFinite(alertMs) || Date.parse(t) >= alertMs);
    if (!after.length) continue;
    const peakPoint = after.reduce((a, b) => (b[1] > a[1] ? b : a));
    const peak = peakPoint[1];
    const floor = Math.max(s.baseline, signal === "error_ratio" ? 0.001 : 0.01);
    if (peak < floor * 1.5) continue;
    out.push({
      label: `${SIGNAL_LABEL[signal]} · ${s.service}`,
      peak: formatSignal(signal, peak),
      now: formatSignal(signal, s.current),
      backToBaseline: s.current <= floor * 1.5,
      baseline: formatSignal(signal, s.baseline),
      peakAt: peakPoint[0],
      nowAt: s.points.at(-1)?.[0] ?? null,
      series: s,
    });
  }
  return out;
}

/**
 * Lý do không có dòng trước → sau (G6-17): /context lỗi hẳn hoặc Prometheus báo lỗi trong độ phủ (quá hạn giữ dữ liệu,
 * không kết nối…). Trước đây khối này biến mất im lặng mà banner "Đã xử lý" vẫn như đã kiểm. null = đọc được.
 */
export function prometheusGap(ctx: IncidentContext | null | undefined, error: string | null | undefined): string | null {
  if (!ctx) return error ? `Không đọc được Prometheus: ${error}` : null;
  const prom = ctx.coverage.find((c) => c.source === "prometheus");
  if (prom && !prom.ok) return `Không đọc được Prometheus: ${prom.detail || "không rõ lỗi"}`;
  return null;
}

/** "38 s" / "2 phút 5 s" giữa hai mốc; null nếu thiếu. */
export function durationLabel(from: string | null | undefined, to: string | null | undefined): string | null {
  if (!from || !to) return null;
  const s = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  if (!Number.isFinite(s) || s < 0) return null;
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return s % 60 ? `${m} phút ${s % 60} s` : `${m} phút`;
}
