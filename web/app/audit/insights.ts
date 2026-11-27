// Bổ sung màn Audit log (benchmark: PagerDuty Audit Trail / Analytics, Grafana Explore log volume, ServiceNow, SAP):
// thẻ tóm tắt, lượng sự kiện theo thời gian, xuất CSV. Thuần (có unit test), chỉ dùng bản ghi đã tải từ GET /audit.
import type { AuditRecord } from "@/lib/types";

import { actionLabel, OUTCOME_LABEL, reasonOf, RESOURCE_LABEL, resourceType, roleLabel, summaryOf, type AuditOutcome } from "./display";

const ts = (iso: string) => Date.parse(iso);

export interface AuditSummary {
  total: number;
  blocked: number;
  error: number;
  /** Số lần Team Lead duyệt đề xuất (action proposal.approve, kết quả ok). */
  approvals: number;
}

export function summarize(rows: AuditRecord[]): AuditSummary {
  return {
    total: rows.length,
    blocked: rows.filter((r) => r.outcome === "blocked").length,
    error: rows.filter((r) => r.outcome === "error").length,
    approvals: rows.filter((r) => r.action === "proposal.approve" && r.outcome === "ok").length,
  };
}

export interface VolumeBucket {
  start: number;
  end: number;
  label: string;
  ok: number;
  blocked: number;
  error: number;
}

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;
const pad = (n: number) => n.toString().padStart(2, "0");

/** Độ rộng cột theo khoảng thời gian của dữ liệu: ≤ 2 giờ → 5 phút, ≤ 2 ngày → 1 giờ, còn lại → 1 ngày. */
export function bucketSize(spanMs: number): number {
  if (spanMs <= 2 * HOUR) return 5 * MIN;
  if (spanMs <= 2 * DAY) return HOUR;
  return DAY;
}

/**
 * Lượng sự kiện theo thời gian (cột chồng OK / Bị chặn / Lỗi). `window` = khoảng cố định (vd. bộ lọc "24 giờ qua"),
 * không có thì lấy từ bản ghi cũ nhất tới mới nhất. Cột theo giờ máy người dùng.
 */
export function volume(rows: AuditRecord[], window?: { from: number; to: number }): VolumeBucket[] {
  const times = rows.map((r) => ts(r.at)).filter(Number.isFinite);
  if (!times.length) return [];
  const from = window?.from ?? Math.min(...times);
  const to = window?.to ?? Math.max(...times);
  const size = bucketSize(to - from);
  const align = (t: number) => {
    if (size === DAY) {
      const d = new Date(t);
      d.setHours(0, 0, 0, 0);
      return d.getTime();
    }
    return Math.floor(t / size) * size;
  };
  const first = align(from);
  const count = Math.max(1, Math.floor((align(to) - first) / size) + 1);
  const out: VolumeBucket[] = Array.from({ length: count }, (_, i) => {
    const start = first + i * size;
    const d = new Date(start);
    const label = size === DAY ? `${pad(d.getDate())}/${pad(d.getMonth() + 1)}` : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    return { start, end: start + size, label, ok: 0, blocked: 0, error: 0 };
  });
  for (const r of rows) {
    const i = Math.floor((align(ts(r.at)) - first) / size);
    if (i >= 0 && i < out.length) out[i][r.outcome as AuditOutcome] += 1;
  }
  return out;
}

// ---------- CSV ----------

const CSV_HEADER = ["ID", "Thời gian (ISO)", "Người thực hiện", "Vai trò", "Hành động", "Mã hành động", "Loại đối tượng", "Đối tượng", "Kết quả", "Lý do", "Tóm tắt", "Hash"];

function cell(v: string | number | null | undefined): string {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\r\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** CSV (RFC 4180, dấu phẩy) của các bản ghi đang lọc, cũ → mới không đổi thứ tự hiển thị (mới nhất trước). */
export function toCsv(rows: AuditRecord[]): string {
  const lines = rows.map((r) =>
    [
      r.id,
      r.at,
      r.actor,
      roleLabel(r),
      actionLabel(r.action),
      r.action,
      RESOURCE_LABEL[resourceType(r)],
      r.target,
      OUTCOME_LABEL[r.outcome],
      reasonOf(r),
      summaryOf(r),
      r.hash,
    ]
      .map(cell)
      .join(","),
  );
  return [CSV_HEADER.join(","), ...lines].join("\r\n");
}

/** Tải CSV về máy: thêm BOM UTF-8 để Excel đọc đúng tiếng Việt. */
export function downloadCsv(rows: AuditRecord[], now = new Date()): void {
  const blob = new Blob(["﻿", toCsv(rows)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `audit-log-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
