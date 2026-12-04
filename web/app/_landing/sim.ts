// Mô phỏng incident trên trang chào mừng (G5-32): dữ liệu kịch bản, KHÔNG gọi backend.
// Quy tắc duyệt bám src/hitl/policy.py: SoD kiểm trước vai trò, chỉ Team Lead khác người gửi được duyệt.

export const SIM_STAGES = ["Phát hiện", "Điều tra RCA", "Bằng chứng", "Đề xuất", "Phê duyệt HITL"] as const;

export const REQUESTER = "sre1";

export type Approver = "sre1" | "sre2" | "lead1";

export interface Decision {
  ok: boolean;
  status: number;
  code: string;
  message: string;
}

export function decide(approver: Approver, requester: string = REQUESTER): Decision {
  if (approver === requester) {
    return { ok: false, status: 403, code: "SELF_APPROVAL_FORBIDDEN", message: "Người gửi duyệt không được tự phê duyệt (SoD)." };
  }
  if (approver !== "lead1") {
    return { ok: false, status: 403, code: "ROLE_FORBIDDEN", message: "Chỉ Team Lead được phê duyệt." };
  }
  return { ok: true, status: 200, code: "APPROVED", message: "Đã duyệt. Policy kiểm tra lại rồi Executor chạy rollout_restart paymentservice." };
}

export const SIM_ALERTS = ["MemoryNearLimit paymentservice", "ServiceErrorRateHigh checkoutservice", "ServiceLatencyHigh frontend"];

export const SIM_TOOLS = ["query_metrics paymentservice", "search_logs paymentservice", "get_traces checkoutservice"];

export const SIM_EVIDENCE = [
  { id: "m-17", source: "Metrics", text: "Memory của paymentservice tăng liên tục từ 01:52." },
  { id: "l-03", source: "Logs", text: "OOMKilled 3 lần, exit code 137." },
];
