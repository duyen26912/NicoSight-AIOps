// Dòng thời gian của đoạn "video" Xem Nico AI (G5-32), theo trang 2 tài liệu ITOPS-03 Platform Guide.
// Video dựng bằng giao diện, không phải file: mỗi khung là một hàm của thời điểm t (giây). Dữ liệu là mô phỏng.

export const DURATION = 12.5;
/** Từ mốc này chuyển từ màn chẩn đoán sang 4 card tổng kết. */
export const SUMMARY_AT = 6.8;

export const CHAPTERS = [
  { label: "1. Phát hiện", at: 0 },
  { label: "2. Chẩn đoán RCA", at: 1.8 },
  { label: "3. Duyệt HITL", at: 4.8 },
  { label: "4. Tổng kết 4 card", at: SUMMARY_AT },
];

export const RCA_TEXT = "Rò rỉ bộ nhớ ở paymentservice lúc 01:52 (OOMKilled ×3).";

export function chapterAt(t: number): number {
  return CHAPTERS.reduce((found, c, i) => (t >= c.at ? i : found), 0);
}

const ratio = (t: number, from: number, length: number) => Math.max(0, Math.min(1, (t - from) / length));

export function frameAt(t: number) {
  return {
    summary: t >= SUMMARY_AT,
    incidents: t >= 0.1,
    selected: t >= 0.45,
    agent: t >= 0.9,
    typed: RCA_TEXT.slice(0, Math.floor(ratio(t, 1.6, 1.8) * RCA_TEXT.length)),
    typing: t >= 1.6 && t < 3.45,
    grounding: ratio(t, 1.7, 1.6),
    groundingLabel: t >= 3.3,
    remediation: t >= 3.6,
    evidence: t >= 4.75 && t < 5.65,
    approved: t >= 5.9,
  };
}

/** Con trỏ ảo: đi tới nút Xem bằng chứng, bấm, rồi sang nút Duyệt. `blend` 0 = nút bằng chứng, 1 = nút Duyệt. */
export function cursorAt(t: number): { enter: number; blend: number } | null {
  if (t < 4.2 || t > 6.5) return null;
  const ease = (p: number) => 1 - (1 - p) ** 3;
  return { enter: ease(ratio(t, 4.2, 0.5)), blend: ease(ratio(t, 5.35, 0.5)) };
}
