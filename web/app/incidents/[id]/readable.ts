// Hiển thị số / nhãn dễ đọc (G6-17 phần 8, chủ đề K). Chỉ đổi CÁCH HIỆN, dữ liệu backend giữ nguyên. Thuần, có test
// (readable.test.ts).
//   - tidyNumbers: số thực dài trong chữ tự do (annotation alert `{{ $value }}`, text evidence) → 2 chữ số
//   - evidenceKindLabel: nhãn nguồn theo `ref.tool` (alert không phải "Metrics", trạng thái pod không phải "Log")
//   - suspectScores: điểm Top-5 thô (BARO 6802.0 vs 15.0) → tên phương pháp + đọc tương đối
//   - impactView: card ảnh hưởng — đỉnh trong sự cố vs giá trị cuối cửa sổ, đã về nền chưa, "gấp ~80× nền"
import { EVIDENCE_SOURCE_LABEL } from "@/components/incident-display";
import { RANK_METHOD_LABEL } from "@/lib/i18n";
import type { Evidence, ImpactSeries, ImpactSignal, Suspect } from "@/lib/types";

// ---------------- số trong chữ tự do ----------------

/**
 * Số thực có ≥ 3 chữ số thập phân đứng riêng (không phải một phần của IP "10.43.123.184", giờ "15:18:10.039" hay
 * phiên bản "v0.10.7"): ≥ 1 → 2 chữ số thập phân, < 1 → 3 chữ số có nghĩa; bỏ số 0 thừa.
 */
const LONG_FLOAT = /(?<![\w.:])(-?\d+\.\d{3,})(?![\d.:])/g;

export function tidyNumber(v: number): string {
  if (!Number.isFinite(v)) return String(v);
  const a = Math.abs(v);
  const s = a >= 1 || a === 0 ? v.toFixed(2) : v.toPrecision(3);
  return String(Number(s));
}

/** "restarted 1.0526315789473684 times" → "restarted 1.05 times". Chỉ dùng khi hiển thị. */
export function tidyNumbers(text: string): string {
  return text.replace(LONG_FLOAT, (m) => tidyNumber(Number(m)));
}

// Giờ trần "HH:MM:SS" trong text bằng chứng do backend in theo UTC (collect.py `%H:%M:%S`), trong khi trang hiện giờ
// trình duyệt → gắn "UTC" để khỏi đọc nhầm (G6-17, G). ISO "…T15:00:00" không khớp (không có ranh giới từ trước số).
const BARE_CLOCK = /\b([01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?\b(?! ?UTC)(?!Z)/g;

export function markUtc(text: string): string {
  return text.replace(BARE_CLOCK, (m) => `${m} UTC`);
}

/** Text bằng chứng để hiển thị: làm tròn số thực dài + đánh dấu giờ UTC. Không dùng cho text gửi LLM. */
export function evidenceDisplayText(text: string): string {
  return markUtc(tidyNumbers(text));
}

/** Tỉ lệ gần đúng để đọc: 453.5 → "450", 79.89 → "80", 3.24 → "3.2". */
export function approxRatio(r: number): string {
  if (!Number.isFinite(r)) return "—";
  if (r >= 100) return String(Number(r.toPrecision(2)));
  if (r >= 10) return String(Math.round(r));
  return String(Number(r.toFixed(1)));
}

// ---------------- nhãn nguồn bằng chứng ----------------

/**
 * Nhãn theo tool đã sinh bằng chứng. `source` của backend gộp nhiều loại (alert và dòng xếp hạng thống kê nằm trong
 * `metrics`, trạng thái pod nằm trong `logs`), người đọc tưởng đã đọc metric / log thật.
 */
const TOOL_LABEL: Record<string, string> = {
  alert: "Alert",
  "k8s.pods": "Trạng thái pod",
  fault_hint: "Gợi ý thống kê (suy luận)",
  rank_suspects: "Xếp hạng thống kê",
};

export function evidenceKindLabel(ev: Pick<Evidence, "source" | "ref">): string {
  const tool = typeof ev.ref?.tool === "string" ? ev.ref.tool : "";
  return TOOL_LABEL[tool] ?? EVIDENCE_SOURCE_LABEL[ev.source] ?? ev.source;
}

// ---------------- điểm Top-5 ----------------

export const methodLabel = (key: string) => RANK_METHOD_LABEL[key.toLowerCase()] ?? key;

export interface ScoreReading {
  /** Phương pháp đã chạy, vd. "BARO" (nhiều phương pháp: nối bằng " + "). */
  method: string;
  /** Đọc tương đối: "gấp ~450× #2" (hạng 1) / "~1/450 điểm #1" (hạng sau); null khi không so được. */
  relative: string | null;
  /** Tooltip: điểm thô từng phương pháp. */
  raw: string;
}

/**
 * Điểm BARO là thang thô (không chuẩn hoá, không phải xác suất): so tương đối với nghi phạm khác mới đọc được.
 * Hạng 1 so với hạng 2; các hạng sau so với hạng 1.
 */
export function suspectScores(top5: Suspect[]): Map<string, ScoreReading> {
  const rows = [...top5].sort((a, b) => a.rank - b.rank);
  const first = rows[0];
  const out = new Map<string, ScoreReading>();
  rows.forEach((s, i) => {
    const keys = Object.keys(s.per_method ?? {});
    const method = keys.length ? keys.map(methodLabel).join(" + ") : "điểm thống kê";
    const raw = [
      ...keys.map((k) => `${methodLabel(k)}: ${tidyNumber(s.per_method[k])}`),
      ...(keys.length === 1 && s.per_method[keys[0]] === s.score ? [] : [`điểm tổng: ${tidyNumber(s.score)}`]),
    ].join(" · ");
    let relative: string | null = null;
    if (i === 0) {
      const second = rows[1];
      if (!second) relative = "nghi phạm duy nhất";
      else if (second.score > 0 && s.score > 0) relative = `gấp ~${approxRatio(s.score / second.score)}× #${second.rank}`;
    } else if (first.score > 0 && s.score >= 0) {
      const share = s.score / first.score;
      relative =
        share >= 0.1
          ? `~${Math.round(share * 100)}% điểm #${first.rank}`
          : share > 0
            ? `~1/${approxRatio(1 / share)} điểm #${first.rank}`
            : `0 điểm`;
    }
    out.set(s.service, { method, relative, raw: `${raw} (thang thô, chỉ so sánh giữa các service)` });
  });
  return out;
}

// ---------------- card ảnh hưởng ----------------

/** Sàn của nền (khớp `recoveries` / backend): nền ~0 thì so với 0,1 % lỗi / 10 ms. */
const SIGNAL_FLOOR: Record<ImpactSignal, number> = { error_ratio: 0.001, latency_p99_seconds: 0.01, request_rate: 0 };
/** "Về mức nền" = trong 1,5 × nền (giảm: ≥ nền / 1,5). */
export const BACK_FACTOR = 1.5;

export interface ImpactView {
  /** Hướng lệch theo trung bình sau alert: lưu lượng tụt là "down". */
  direction: "up" | "down";
  /** Cực trị sau alert (đỉnh khi up, đáy khi down) và lúc nào. */
  peak: number | null;
  peakAt: string | null;
  /** Điểm cuối cửa sổ (không phải "bây giờ": incident đã đóng thì là resolved_at + 5'). */
  last: number | null;
  lastAt: string | null;
  /** Điểm cuối đã về trong ngưỡng nền chưa; null khi thiếu nền. */
  back: boolean | null;
  /** "TB sau alert gấp ~80× nền" / "TB sau alert chỉ ~40% nền"; null khi không có tỉ lệ. */
  ratioLabel: string | null;
  /** Hiện "đỉnh → giờ" thay cho một số: có lệch và (incident đã đóng hoặc đã về nền). */
  showPeakNow: boolean;
  /** Màu card: còn lệch (đỏ) · đã lệch nhưng về nền · bình thường. */
  tone: "critical" | "recovered" | "normal";
}

export function impactView(s: ImpactSeries, alertTime: string | null | undefined, resolved: boolean): ImpactView {
  const direction = s.ratio !== null && s.ratio < 1 ? "down" : "up";
  const alertMs = Date.parse(alertTime ?? "");
  const after = s.points.filter(([t]) => !Number.isFinite(alertMs) || Date.parse(t) >= alertMs);
  let peakPoint: [string, number] | null = null;
  for (const p of after) {
    if (!peakPoint || (direction === "up" ? p[1] > peakPoint[1] : p[1] < peakPoint[1])) peakPoint = p;
  }
  const lastPoint = s.points.at(-1) ?? null;
  const last = s.current ?? lastPoint?.[1] ?? null;
  let back: boolean | null = null;
  if (s.baseline !== null && last !== null) {
    const floor = Math.max(s.baseline, SIGNAL_FLOOR[s.signal]);
    back = direction === "up" ? last <= floor * BACK_FACTOR : last >= floor / BACK_FACTOR;
  }
  const ratioLabel =
    s.ratio === null
      ? null
      : s.ratio >= 1
        ? `TB sau alert gấp ~${approxRatio(s.ratio)}× nền`
        : `TB sau alert chỉ ~${Math.round(s.ratio * 100)}% nền`;
  const bad = s.level > 0;
  return {
    direction,
    peak: peakPoint?.[1] ?? null,
    peakAt: peakPoint?.[0] ?? null,
    last,
    lastAt: lastPoint?.[0] ?? null,
    back,
    ratioLabel,
    showPeakNow: bad && peakPoint !== null && (resolved || back === true),
    tone: !bad ? "normal" : back === true ? "recovered" : "critical",
  };
}

// ---------------- cửa sổ incident ----------------

const BEFORE_ALERT_MS = 30 * 60 * 1000;

/**
 * Đầu cửa sổ incident cho lệnh `kubectl logs --since-time` của bằng chứng không có giờ: cửa sổ của /context (30' trước
 * alert đầu), chưa có thì opened_at − 30'. Không đoán theo giờ bấm.
 */
export function incidentWindowStart(
  incident: { opened_at: string | null | undefined },
  ctx: { window_start: string } | null | undefined,
): string | null {
  if (ctx?.window_start) return ctx.window_start;
  const t = Date.parse(incident.opened_at ?? "");
  return Number.isFinite(t) ? new Date(t - BEFORE_ALERT_MS).toISOString() : null;
}

// ---------------- thời gian của alert ----------------

const secondsLabel = (ms: number) => {
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return s % 60 ? `${m} phút ${s % 60} s` : `${m} phút`;
};

/**
 * Độ trễ webhook (received_at − starts_at: group_wait của Alertmanager + mạng) và thời gian firing (tới ends_at, còn
 * firing thì tới bây giờ). null khi thiếu / sai giờ.
 */
export function alertTiming(
  alert: { starts_at: string; ends_at: string | null; received_at: string; status: "firing" | "resolved" },
  nowMs: number,
): { delay: string | null; firing: string | null; ongoing: boolean } {
  const s = Date.parse(alert.starts_at);
  const r = Date.parse(alert.received_at);
  const e = alert.ends_at ? Date.parse(alert.ends_at) : alert.status === "firing" ? nowMs : NaN;
  const delay = Number.isFinite(s) && Number.isFinite(r) ? (r >= s ? secondsLabel(r - s) : `sớm hơn ${secondsLabel(s - r)}`) : null;
  const firing = Number.isFinite(s) && Number.isFinite(e) && e >= s ? secondsLabel(e - s) : null;
  return { delay, firing, ongoing: !alert.ends_at && alert.status === "firing" };
}
