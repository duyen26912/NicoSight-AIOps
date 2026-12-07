// Hàm thuần của tab "Tổng quan" (G5-22): dòng tiêu đề dựng theo mẫu (không LLM), định dạng golden signal kèm nền,
// "vì sao không phải hạng 1", 3 bằng chứng mạnh nhất, kết luận của agent cho từng nghi phạm, chip gợi ý chat theo trạng
// thái, trích ID bằng chứng trong câu trả lời chat. Chỉ dùng dữ liệu backend trả (incident + /context); thiếu thì nói thiếu.
import {
  actionSentence,
  FAULT_TYPE_LABEL,
  NO_ACTION_REASON_LABEL,
  PROPOSAL_STATUS_LABEL,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import type {
  ChangeKind,
  Evidence,
  ImpactSeries,
  ImpactSignal,
  IncidentContext,
  IncidentDetail,
  Proposal,
  RCAResult,
  Suspect,
} from "@/lib/types";

import { primaryProposals } from "./proposal-select";

export const SIGNAL_LABEL: Record<ImpactSignal, string> = {
  error_ratio: "Tỉ lệ lỗi",
  latency_p99_seconds: "Latency p99",
  request_rate: "Lưu lượng",
};

const trim = (n: number, digits: number) => Number(n.toFixed(digits)).toString();

/** 0.061 → "6.1%", 1.8 (s) → "1.8 s", 0.24 → "240 ms", 44 → "44 req/s". */
export function formatSignal(signal: ImpactSignal, v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  if (signal === "error_ratio") return `${trim(v * 100, v < 0.01 ? 2 : 1)}%`;
  if (signal === "latency_p99_seconds") return v < 1 ? `${Math.round(v * 1000)} ms` : `${trim(v, 1)} s`;
  return `${trim(v, v < 10 ? 1 : 0)} req/s`;
}

/** "6.1% (nền 0.4%)" — số không có nền thì ghi rõ. */
export function signalWithBaseline(s: ImpactSeries): string {
  const base = s.baseline === null ? "chưa có nền" : `nền ${formatSignal(s.signal, s.baseline)}`;
  return `${formatSignal(s.signal, s.current)} (${base})`;
}

/** Tín hiệu lệch nặng nhất của service đầu vào: mức lệch cao nhất, ưu tiên lỗi → latency → lưu lượng. */
export function worstImpact(ctx: IncidentContext | null | undefined): ImpactSeries | null {
  const order: ImpactSignal[] = ["error_ratio", "latency_p99_seconds", "request_rate"];
  const items = (ctx?.impact ?? []).filter((s) => s.level > 0);
  items.sort((a, b) => b.level - a.level || order.indexOf(a.signal) - order.indexOf(b.signal));
  return items[0] ?? null;
}

export type HeadlineTone = "critical" | "warning" | "info" | "success";

export interface Headline {
  title: string;
  sub: string;
  tone: HeadlineTone;
}

const userImpact = (ctx: IncidentContext | null | undefined): string | null => {
  const w = worstImpact(ctx);
  return w ? `${w.service}: ${SIGNAL_LABEL[w.signal].toLowerCase()} ${signalWithBaseline(w)}` : null;
};

/** Một câu tóm tắt đầu trang, dựng theo mẫu từ trạng thái + kết luận + ảnh hưởng. */
export function headline(incident: IncidentDetail, ctx?: IncidentContext | null): Headline {
  const rca = incident.rca;
  const impact = userImpact(ctx);
  const alerted = incident.services.join(", ") || "chưa rõ service";
  const path = rca?.propagation_path.length ? `lan qua ${rca.propagation_path.join(" → ")}` : null;
  const parts = (...xs: (string | null | undefined)[]) => xs.filter(Boolean).join(" · ");

  if (incident.status === "resolved") {
    const cause = rca?.root_cause ? `${rca.root_cause}${rca.fault_type ? ` · ${FAULT_TYPE_LABEL[rca.fault_type]}` : ""}` : null;
    return {
      title: cause ? `Đã xử lý: ${cause}` : "Đã xử lý",
      sub: parts(impact ? `hiện tại ${impact}` : null, path),
      tone: "success",
    };
  }
  if (!rca) {
    const running = incident.status === "new" || incident.status === "diagnosing";
    return {
      title: running ? `Đang chẩn đoán: alert trên ${alerted}` : `Chưa có kết quả chẩn đoán · alert trên ${alerted}`,
      sub: parts(impact ? `Người dùng: ${impact}` : null, `${incident.alert_ids.length} alert`),
      tone: "warning",
    };
  }
  if (rca.confidence === "uncertain" || !rca.root_cause) {
    return {
      title: `Chưa đủ bằng chứng để kết luận · alert trên ${alerted}`,
      sub: parts(impact ? `Người dùng: ${impact}` : null, "cần SRE điều tra tiếp"),
      tone: "warning",
    };
  }
  const fault = rca.fault_type ? ` · ${FAULT_TYPE_LABEL[rca.fault_type]}` : "";
  return {
    title: `${rca.root_cause}${fault}${impact ? ` → ${impact}` : ""}`,
    sub: parts(path, `${incident.alert_ids.length} alert gộp thành 1 incident`),
    tone: "critical",
  };
}

/** Nghi phạm hạng 1 của tầng thống kê khi agent kết luận service KHÁC, kèm lý do agent loại (nếu có). */
export function whyNotTop(rca: RCAResult | null | undefined): { suspect: Suspect; reason: string | null; evidenceIds: string[] } | null {
  if (!rca?.root_cause || !rca.top5.length) return null;
  const top = [...rca.top5].sort((a, b) => a.rank - b.rank)[0];
  if (top.service === rca.root_cause) return null;
  const ruled = rca.ruled_out.find((r) => r.service === top.service);
  return { suspect: top, reason: ruled?.reason ?? null, evidenceIds: ruled?.evidence_ids ?? [] };
}

export type Verdict = { kind: "root" } | { kind: "ruled_out"; reason: string; evidenceIds: string[] } | { kind: "unchecked" };

/** Kết luận của agent cho một nghi phạm: nguyên nhân gốc, đã loại (lý do), hoặc agent không nêu. */
export function verdictFor(rca: RCAResult, service: string): Verdict {
  if (rca.root_cause === service) return { kind: "root" };
  const r = rca.ruled_out.find((x) => x.service === service);
  return r ? { kind: "ruled_out", reason: r.reason, evidenceIds: r.evidence_ids } : { kind: "unchecked" };
}

/** Tối đa `n` bằng chứng: của service gốc trước, mỗi nguồn (metrics / logs / traces) một cái trước khi lấy thêm. */
export function topEvidence(rca: RCAResult | null | undefined, n = 3): Evidence[] {
  if (!rca) return [];
  const ranked = [...rca.evidence].sort((a, b) => Number(b.service === rca.root_cause) - Number(a.service === rca.root_cause));
  const picked: Evidence[] = [];
  const seen = new Set<string>();
  for (const e of ranked) {
    if (picked.length < n && !seen.has(e.source)) {
      picked.push(e);
      seen.add(e.source);
    }
  }
  for (const e of ranked) if (picked.length < n && !picked.includes(e)) picked.push(e);
  return picked;
}

export const CHANGE_LABEL: Record<ChangeKind, string> = {
  oom_killed: "OOMKilled",
  container_restart: "Container restart",
  crash_loop: "CrashLoopBackOff",
  pod_created: "Pod mới",
  k8s_warning: "K8s Warning",
  rollout: "Rollout",
  image_change: "Đổi image",
  proposal_executed: "Đề xuất đã chạy",
  config_change: "Đổi cấu hình",
  scale: "Scale",
  external_change: "Thay đổi (CD / ngoài)",
};

export const SOURCE_LABEL: Record<IncidentContext["coverage"][number]["source"], string> = {
  prometheus: "Prometheus",
  k8s_pods: "K8s pod",
  k8s_events: "K8s event",
  k8s_replicasets: "K8s rollout",
  proposals: "Đề xuất",
  change_log: "Sổ thay đổi",
};

/** Câu hỏi về quá trình chẩn đoán (G5-34: tool chat `get_diagnosis_trace` đọc sổ bước G5-30). */
export const TRACE_CHIP = "NicoSight đã kiểm tra những gì?";

const MINUTE = 60_000;
// Cùng định nghĩa `window_of` của backend (src/services/incident_context.py): alert sớm nhất − 30' → bây giờ, tối đa
// alert + 90', dừng 5' sau resolved. Chat cạnh trang incident mặc định đọc đúng cửa sổ này (G6-17 H).
const BEFORE_ALERT = 30 * MINUTE;
const MAX_AFTER_ALERT = 90 * MINUTE;
const AFTER_RESOLVED = 5 * MINUTE;
/** Chip "N phút qua" chỉ còn đúng khi alert nằm trong 30 phút gần nhất; cũ hơn thì nói theo cửa sổ incident. */
const RECENT = 30 * MINUTE;

export interface ChatWindow {
  alert: Date;
  start: Date;
  end: Date;
  /** Incident đã resolved hoặc alert cũ hơn 30': "30 phút qua" không còn thấy sự cố. */
  stale: boolean;
}

/** Cửa sổ incident cho chip chat (giờ tuyệt đối). */
export function chatWindow(incident: IncidentDetail, now: Date = new Date()): ChatWindow {
  const starts = incident.alerts.map((a) => Date.parse(a.starts_at)).filter(Number.isFinite);
  const alert = starts.length ? Math.min(...starts) : Date.parse(incident.opened_at);
  let end = Math.min(now.getTime(), alert + MAX_AFTER_ALERT);
  const resolved = incident.resolved_at ? Date.parse(incident.resolved_at) : NaN;
  if (Number.isFinite(resolved)) end = Math.min(end, resolved + AFTER_RESOLVED);
  const start = alert - BEFORE_ALERT;
  end = Math.max(end, start + MINUTE);
  return {
    alert: new Date(alert),
    start: new Date(start),
    end: new Date(end),
    stale: incident.status === "resolved" || now.getTime() - alert > RECENT,
  };
}

const pad2 = (n: number) => String(n).padStart(2, "0");
/** "14:48" giờ địa phương (như mọi giờ khác trên trang). */
const hhmm = (d: Date) => `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
/** "2026-12-06T14:48:00Z": mốc tuyệt đối gửi cho agent, tool chat nhận ISO 8601 UTC. */
const isoUtc = (d: Date) => `${d.toISOString().slice(0, 19)}Z`;

export interface ChatChip {
  /** Chữ trên chip. */
  label: string;
  /** Câu gửi cho agent: chip theo cửa sổ incident mang mốc giờ tuyệt đối (ISO, UTC) để tool đọc đúng khung. */
  question: string;
}

/** Chip đọc telemetry: incident còn mới thì hỏi "N phút qua"; đã cũ / đã resolved thì hỏi quanh lúc alert. */
function telemetryChip(w: ChatWindow, what: string, recent: string): ChatChip {
  if (!w.stale) return { label: recent, question: recent };
  return {
    label: `${what} quanh lúc alert (${hhmm(w.start)}–${hhmm(w.end)})`,
    question: `${what} trong cửa sổ incident, từ ${isoUtc(w.start)} đến ${isoUtc(w.end)} (UTC; alert sớm nhất ${isoUtc(w.alert)})?`,
  };
}

const plain = (text: string): ChatChip => ({ label: text, question: text });

/** Câu gợi ý cho chat theo trạng thái incident (bấm là gửi). */
export function incidentChips(incident: IncidentDetail, now: Date = new Date()): ChatChip[] {
  const rca = incident.rca;
  const root = rca?.root_cause;
  const top = whyNotTop(rca);
  const pending = incident.proposals.find((p) => p.status === "pending" || p.status === "draft");
  const w = chatWindow(incident, now);
  const golden = telemetryChip(w, "Golden signals của các service có alert", "Golden signals của các service có alert 30 phút qua?");
  const logs = (svc: string) => telemetryChip(w, `Log lỗi của ${svc}`, `Log lỗi gần đây của ${svc}`);
  if (incident.status === "resolved") {
    return [plain("Tóm tắt incident này cho post-mortem"), plain("Có incident tương tự trước đây không?"), golden];
  }
  if (!rca) return [plain("Alert của incident này nói gì?"), golden];
  if (rca.confidence === "uncertain" || !root) {
    return [
      plain("Vì sao agent chưa kết luận được?"),
      logs(incident.services[0] ?? "service có alert"),
      telemetryChip(w, "K8s event bất thường", "Có K8s event bất thường nào trong 30 phút qua?"),
      plain(TRACE_CHIP),
    ];
  }
  return [
    plain(pending ? `${actionSentence(pending)} có ảnh hưởng gì?` : `Nên làm gì với ${root}?`),
    plain(top ? `Vì sao không phải ${top.suspect.service}?` : `Bằng chứng nào cho thấy ${root} là nguyên nhân?`),
    logs(root),
    plain("Lần trước gặp lỗi tương tự xử lý thế nào?"),
    plain(TRACE_CHIP),
  ];
}

/** Chữ trên chip (ô hỏi nhanh, khung chat). Bấm chip gửi `chipQuestion` của chữ đó. */
export function chatChips(incident: IncidentDetail, now: Date = new Date()): string[] {
  return incidentChips(incident, now).map((c) => c.label);
}

/** Câu thật gửi cho agent: chữ của một chip → câu có mốc giờ tuyệt đối; câu người dùng tự gõ giữ nguyên. */
export function chipQuestion(incident: IncidentDetail, text: string, now: Date = new Date()): string {
  const chips = incidentChips(incident, now).filter((c) => c.question !== c.label);
  // Incident đang diễn ra: cuối cửa sổ = bây giờ, chữ dựng lúc render có thể lệch phút với lúc bấm → khớp theo phần
  // trước giờ "(14:48–15:18)".
  const head = (t: string) => t.replace(/ \(\d{2}:\d{2}–\d{2}:\d{2}\)$/, "");
  return (chips.find((c) => c.label === text) ?? chips.find((c) => head(c.label) === head(text)))?.question ?? text;
}

// c-N: thay đổi trong sổ change_events (rca.changes, G5-26.2).
const EVIDENCE_REF = /\[([mltgc]-\d+)\]/g;

/** ID bằng chứng `[m-1]` trong câu trả lời chat mà incident có thật (theo thứ tự xuất hiện, không trùng). */
export function citedEvidence(text: string, known: readonly string[]): string[] {
  const ids = new Set(known);
  const out: string[] = [];
  for (const m of text.matchAll(EVIDENCE_REF)) if (ids.has(m[1]) && !out.includes(m[1])) out.push(m[1]);
  return out;
}

/** Một phiên chat cho mỗi (tài khoản, incident): mở lại trang là tiếp tục đúng cuộc trò chuyện. */
export const incidentChatKey = (username: string | null | undefined, incidentId: string) =>
  `itops.incident-chat.${username ?? "anonymous"}.${incidentId}`;

export const evidenceAnchor = (id: string) => `evidence-${id}`;

export type NextStepKind = "decide" | "submit" | "running" | "done" | "failed" | "no_action" | "investigate" | "waiting";

export interface NextStep {
  kind: NextStepKind;
  title: string;
  detail: string;
  /** Đề xuất liên quan (nút "Mở đề xuất" cuộn tới card Đề xuất); `expires_at` cho đếm ngược khi chờ duyệt. */
  proposal: Proposal | null;
}

const what = (p: Proposal) => `${p.action} ${p.target}${p.replicas ? ` → ${p.replicas} replica` : ""}`;

/** "Làm gì bây giờ": một câu từ đề xuất chính / no_action / uncertain. Chỉ dữ liệu có thật. */
export function nextStep(incident: IncidentDetail): NextStep {
  const p = primaryProposals(incident)[0] ?? null;
  const rca = incident.rca;
  if (p?.status === "pending") {
    const more = incident.proposals.filter((x) => x.status === "pending").length - 1;
    return {
      kind: "decide",
      title: `Chờ Team Lead duyệt: ${what(p)}`,
      detail: `${p.requester ?? "SRE"} đã gửi; Team Lead (không phải người gửi) duyệt hoặc từ chối.${more > 0 ? ` Còn ${more} đề xuất khác đang chờ.` : ""}`,
      proposal: p,
    };
  }
  if (p?.status === "draft") {
    return {
      kind: "submit",
      title: `Đề xuất chờ gửi duyệt: ${what(p)}`,
      detail: incident.commander
        ? `Incident Commander (${incident.commander}) xem dry-run, rồi gửi Team Lead duyệt.`
        : "Chưa có Incident Commander: SRE gửi duyệt đầu tiên sẽ nhận IC.",
      proposal: p,
    };
  }
  if (p?.status === "executing") return { kind: "running", title: `Đang chạy: ${what(p)}`, detail: "Theo dõi rollout; lỗi sẽ rollback và chuyển người xử lý.", proposal: p };
  if (incident.status === "resolved") {
    return {
      kind: "done",
      title: p?.status === "executed" ? `Đã xử lý bằng ${what(p)}` : "Incident đã xử lý",
      detail: "Việc còn lại: xem lại và lưu post-mortem.",
      proposal: p,
    };
  }
  if (p && (p.status === "rolled_back" || p.status === "escalated")) {
    return { kind: "failed", title: `${what(p)} không thành công (${PROPOSAL_STATUS_LABEL[p.status].toLowerCase()})`, detail: "Cần SRE xử lý tay hoặc tạo đề xuất khác.", proposal: p };
  }
  if (!rca) {
    return { kind: "waiting", title: "Đang chờ kết quả chẩn đoán", detail: "Agent đang chạy; xem Ảnh hưởng và Vừa thay đổi gì bên dưới trong lúc chờ.", proposal: p };
  }
  if (rca.confidence === "uncertain" || !rca.root_cause) {
    return {
      kind: "investigate",
      title: "Chưa có hành động an toàn: cần SRE điều tra",
      detail: rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "Agent không đủ căn cứ để kết luận.",
      proposal: p,
    };
  }
  if (rca.no_action) {
    const na = rca.no_action;
    return {
      kind: "no_action",
      title: `Không có thao tác an toàn trong allowlist${na.handoff ? ` · chuyển cho ${na.handoff}` : ""}`,
      detail: `${NO_ACTION_REASON_LABEL[na.reason] ?? na.reason}: ${na.explanation}`,
      proposal: p,
    };
  }
  return {
    kind: "investigate",
    title: p ? `Đề xuất gần nhất: ${what(p)} (${PROPOSAL_STATUS_LABEL[p.status].toLowerCase()})` : "Chưa có đề xuất",
    detail: "SRE có thể tự tạo đề xuất trong danh sách thao tác cho phép.",
    proposal: p,
  };
}
