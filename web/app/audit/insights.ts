// Bổ sung màn Audit log (benchmark: PagerDuty Audit Trail / Analytics, ServiceNow, SAP):
// thẻ tóm tắt, xuất CSV. Thuần (có unit test), chỉ dùng bản ghi đã tải từ GET /audit.
import type { AuditRecord } from "@/lib/types";

import { actionLabel, OUTCOME_LABEL, reasonOf, RESOURCE_LABEL, resourceType, roleLabel, summaryOf } from "./display";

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

const pad = (n: number) => n.toString().padStart(2, "0");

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
