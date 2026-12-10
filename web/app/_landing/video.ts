// Dòng thời gian của đoạn "video" Xem NicoSight (G5-32), theo trang 2 tài liệu ITOPS-03 Platform Guide.
// Video dựng bằng giao diện, không phải file: mỗi khung là một hàm của thời điểm t (giây). Dữ liệu là mô phỏng.

export const DURATION = 17;
/** Mốc bắt đầu của từng màn. */
export const TRIAGE_AT = 2.2;
export const DIAGNOSE_AT = 4.6;
export const RESOLVE_AT = 9.4;
export const SUMMARY_AT = 12.4;

/** Mỗi chương là một màn: `label` ở thanh điều khiển, `word` và `lead` ở tiêu đề bên trái. */
export const CHAPTERS = [
  { label: "1. Phát hiện", at: 0, word: "Phát hiện.", lead: "50 alert được gom thành 1 incident" },
  { label: "2. Phân loại", at: TRIAGE_AT, word: "Phân loại.", lead: "Xếp hạng service nghi vấn bằng Top-5 RRF" },
  { label: "3. Chẩn đoán và duyệt", at: DIAGNOSE_AT, word: "Chẩn đoán.", lead: "Có bằng chứng xác thực, không phỏng đoán" },
  { label: "4. Khắc phục", at: RESOLVE_AT, word: "Khắc phục.", lead: "Chỉ chạy sau khi Team Lead duyệt" },
  { label: "5. Tổng kết", at: SUMMARY_AT, word: "Làm việc.", lead: "" },
];

export const RCA_TEXT = "Rò rỉ bộ nhớ ở paymentservice lúc 01:52 (OOMKilled ×3).";

export function chapterAt(t: number): number {
  return CHAPTERS.reduce((found, c, i) => (t >= c.at ? i : found), 0);
}

const ratio = (t: number, from: number, length: number) => Math.max(0, Math.min(1, (t - from) / length));
/** Số mốc (tính bằng giây sau `start`) đã đi qua. */
const passed = (t: number, start: number, marks: number[]) => marks.filter((m) => t >= start + m).length;

export function frameAt(t: number) {
  const d = DIAGNOSE_AT;
  return {
    summary: t >= SUMMARY_AT,
    incidents: t >= 0.1,
    selected: t >= 1.1,
    agent: t >= TRIAGE_AT,
    /** Số bước đã xong trong timeline phân loại (0 tới 3), sau đó mới tới đề xuất. */
    steps: passed(t, TRIAGE_AT, [0.35, 0.8, 1.25]),
    proposed: t >= TRIAGE_AT + 1.7,
    typed: RCA_TEXT.slice(0, Math.floor(ratio(t, d + 0.2, 1.8) * RCA_TEXT.length)),
    typing: t >= d + 0.2 && t < d + 2.05,
    grounding: ratio(t, d + 0.3, 1.6),
    groundingLabel: t >= d + 1.9,
    remediation: t >= d + 2.2,
    evidence: t >= d + 3.3 && t < d + 4.1,
    approved: t >= d + 4.35,
    /** Số bước Executor đã chạy xong (0 tới 3). */
    runs: passed(t, RESOLVE_AT, [0.4, 1.1, 1.7]),
    resolved: t >= RESOLVE_AT + 2.1,
  };
}

/** Con trỏ ảo: đi tới nút Xem bằng chứng, bấm, rồi sang nút Duyệt. `blend` 0 = nút bằng chứng, 1 = nút Duyệt. */
/**
 * G7-03: lựa chọn của người xem với hai nút "Xem bằng chứng" / "Duyệt"; null = chưa bấm, nút đi theo video.
 * Đã bấm thì giữ nguyên khi tạm dừng, chuyển bước hay video chạy tiếp; chỉ "Phát lại" đưa về NO_CHOICE.
 */
export type Choice = { evidence: boolean | null; approved: boolean | null };
export const NO_CHOICE: Choice = { evidence: null, approved: null };
type Controls = { evidence: boolean; approved: boolean };

export function controlsAt(t: number, choice: Choice): Controls {
  const f = frameAt(t);
  return { evidence: choice.evidence ?? f.evidence, approved: choice.approved ?? f.approved };
}

/** Bấm một nút: đảo giá trị đang hiện và ghi lại thành lựa chọn của người xem. */
export function choose(choice: Choice, shown: Controls, key: keyof Controls): Choice {
  return { ...choice, [key]: !shown[key] };
}

export function cursorAt(t: number): { enter: number; blend: number } | null {
  if (t < DIAGNOSE_AT + 2.7 || t >= RESOLVE_AT) return null;
  const ease = (p: number) => 1 - (1 - p) ** 3;
  return { enter: ease(ratio(t, DIAGNOSE_AT + 2.7, 0.5)), blend: ease(ratio(t, DIAGNOSE_AT + 3.8, 0.5)) };
}
