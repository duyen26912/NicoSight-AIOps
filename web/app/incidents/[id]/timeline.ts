// Dữ liệu tab Timeline: CHỈ các sự kiện backend trả về trong `incident.timeline` — không dựng thêm sự kiện từ dữ liệu
// khác (spec: "không tạo sự kiện giả"). Mỗi dòng: thời gian · tên sự kiện · người thực hiện (nếu xác định được) · mô tả.
//
// TimelineEvent của backend chỉ có {at, kind, message, alert_id} — KHÔNG có trường actor. Người thực hiện chỉ lấy từ
// dữ liệu có cấu trúc, không phân tích câu chữ của `message`:
//   - alert_* · incident_opened → nguồn alert (alertmanager / pagerduty) tra theo alert_id / alert đầu tiên.
//   - diagnosis_* · rca_completed → AI Agent (pipeline chẩn đoán của backend luôn do agent chạy).
//   - proposal_created / submitted / approved / rejected → created_by / requester / approver của proposal có mốc thời
//     gian tương ứng gần nhất (lệch ≤ 30 s, vì backend ghi mốc proposal và sự kiện cách nhau vài ms–vài giây).
//     Không khớp được (vd. mốc đã bị ghi đè khi gửi duyệt lại) → để trống, không đoán.
//   - proposal_expired · execution_finished · incident_resolved → Hệ thống (backend tự sinh, không do người).
//   - commander_assigned (G5-21) → IC hiện tại khi `commander_since` khớp mốc (≤ 30 s); commander_transferred → để
//     trống (người chuyển chỉ có trong audit, mục Hoạt động).
//   - postmortem_saved · review_closed / returned / reopened (G6-9) → để trống: người lưu / review có trong audit
//     (mục Hoạt động) và trong `message`, không tách từ câu chữ. Review của Team Lead xếp nhóm "Phê duyệt".
import { ACTOR_VI, TIMELINE_CATEGORY_VI, TIMELINE_VI } from "@/lib/i18n";
import type { IncidentDetail, Proposal, TimelineEvent } from "@/lib/types";

/** Tên sự kiện hiển thị theo `kind` của backend (src/hitl/proposals.py, src/services/incident_service.py). */
export const TIMELINE_LABEL: Record<string, string> = TIMELINE_VI;

export const AGENT_ACTOR = ACTOR_VI.agent;
export const SYSTEM_ACTOR = ACTOR_VI.system;
/** Lệch tối đa giữa mốc của proposal và thời điểm sự kiện để coi là cùng một thao tác. */
export const ACTOR_MATCH_MS = 30_000;

/** Nhóm hiển thị (màu + badge) — suy thẳng từ `kind`, chỉ phục vụ UI. */
export type TimelineCategory = "alert" | "diagnosis" | "approval" | "system";

export const TIMELINE_CATEGORY_LABEL: Record<TimelineCategory, string> = TIMELINE_CATEGORY_VI;

export function categoryOf(kind: string): TimelineCategory {
  if (kind.startsWith("alert_")) return "alert";
  if (kind.startsWith("diagnosis_") || kind.startsWith("rca_")) return "diagnosis";
  if (
    kind === "proposal_created" ||
    kind === "proposal_submitted" ||
    kind === "proposal_approved" ||
    kind === "proposal_rejected" ||
    kind === "commander_assigned" ||
    kind === "commander_transferred" ||
    kind.startsWith("review_")
  ) {
    return "approval";
  }
  return "system"; // incident_opened / incident_resolved / proposal_expired / execution_finished / postmortem_saved / kind lạ
}

export interface TimelineRow {
  at: string;
  kind: string;
  category: TimelineCategory;
  /** alert_id của sự kiện (sự kiện alert_*), để UI tra trạng thái / service của alert. */
  alertId: string | null;
  /** Tên sự kiện; kind lạ thì dùng nguyên kind. */
  label: string;
  /** Người / hệ thống thực hiện; null khi không xác định được từ dữ liệu có cấu trúc. */
  actor: string | null;
  /** Mô tả backend ghi kèm (message); null nếu rỗng. */
  description: string | null;
}

const ts = (iso: string | null | undefined) => (iso ? Date.parse(iso) : NaN);
const displayActor = (a: string | null | undefined) => (!a ? null : a === "agent" ? AGENT_ACTOR : a);

/** Proposal có mốc `field` gần `at` nhất trong ACTOR_MATCH_MS. */
function nearestProposal(proposals: Proposal[], field: "created_at" | "submitted_at" | "decided_at", at: number): Proposal | null {
  let best: Proposal | null = null;
  let bestDiff = Infinity;
  for (const p of proposals) {
    const diff = Math.abs(ts(p[field]) - at);
    if (Number.isFinite(diff) && diff <= ACTOR_MATCH_MS && diff < bestDiff) {
      best = p;
      bestDiff = diff;
    }
  }
  return best;
}

function actorOf(e: TimelineEvent, incident: IncidentDetail): string | null {
  const at = ts(e.at);
  switch (e.kind) {
    case "alert_firing":
    case "alert_acknowledged":
    case "alert_resolved":
      return incident.alerts.find((a) => a.id === e.alert_id)?.source ?? null;
    case "incident_opened": {
      const first = [...incident.alerts].sort((a, b) => ts(a.starts_at) - ts(b.starts_at))[0];
      return first?.source ?? null;
    }
    case "diagnosis_started":
    case "rca_completed":
    case "diagnosis_finished":
      return AGENT_ACTOR;
    case "proposal_created":
      return displayActor(nearestProposal(incident.proposals, "created_at", at)?.created_by);
    case "proposal_submitted":
      return displayActor(nearestProposal(incident.proposals, "submitted_at", at)?.requester);
    case "proposal_approved":
    case "proposal_rejected":
      return displayActor(nearestProposal(incident.proposals, "decided_at", at)?.approver);
    case "commander_assigned":
      return incident.commander && Math.abs(ts(incident.commander_since) - at) <= ACTOR_MATCH_MS ? incident.commander : null;
    case "proposal_expired":
    case "execution_finished":
    case "incident_resolved":
      return SYSTEM_ACTOR;
    default:
      return null;
  }
}

/** Timeline theo thời gian (cũ → mới); cùng thời điểm thì giữ thứ tự backend ghi. Không thêm / bớt sự kiện. */
export function buildTimeline(incident: IncidentDetail): TimelineRow[] {
  return incident.timeline
    .map((e, i) => ({ e, i }))
    .sort((a, b) => ts(a.e.at) - ts(b.e.at) || a.i - b.i)
    .map(({ e }) => ({
      at: e.at,
      kind: e.kind,
      category: categoryOf(e.kind),
      alertId: e.alert_id ?? null,
      label: TIMELINE_LABEL[e.kind] ?? e.kind,
      actor: actorOf(e, incident),
      description: e.message?.trim() ? e.message.trim() : null,
    }));
}
