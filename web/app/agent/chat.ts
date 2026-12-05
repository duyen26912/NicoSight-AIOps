// Hàm thuần của trang chat chỉ đọc (G5-08): chữ hiển thị cho tool / chi phí / lỗi và câu trả lời mock.
import type { ChatResponse, ChatToolCall, ChatToolError } from "@/lib/types";

export const SUGGESTIONS = [
  "Tóm tắt các incident đang mở",
  "Tỉ lệ lỗi của paymentservice trong 30 phút gần đây?",
  "Log của checkoutservice có lỗi gì gần đây?",
  "Pod của cartservice có sự kiện K8s nào bất thường?",
];

const TOOL_ERROR_LABEL: Record<ChatToolError, string> = {
  unknown_tool: "Không có tool này",
  write_forbidden: "Bị chặn: chat chỉ đọc",
  bad_args: "Tham số sai",
  source_error: "Nguồn dữ liệu lỗi",
};

export const toolErrorLabel = (error: ChatToolCall["error"]): string => (error ? (TOOL_ERROR_LABEL[error] ?? error) : "Lỗi");

/** Tham số tool trên một dòng: `service=paymentservice, minutes=15`. */
export const formatToolArgs = (args: ChatToolCall["args"] | undefined): string =>
  Object.entries(args ?? {})
    .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(", ");

/** Chi phí LLM của một câu trả lời; 0 hoặc không có (lịch sử cũ, timeout) thì không hiện. */
export const formatCost = (usd: number | undefined): string | null =>
  !usd || usd < 0 ? null : usd < 0.0001 ? "< $0.0001" : `$${usd.toFixed(4)}`;

export const RATE_LIMITED_MESSAGE = "Bạn đang hỏi quá nhanh hoặc đã hết lượt hỏi. Đợi một lúc rồi gửi lại.";

export const isRateLimited = (e: { status: number; code: string }): boolean => e.status === 429 || e.code === "RATE_LIMITED";

/** Câu hiện khi bị 429: thông điệp của backend (quá số câu / phút, G5-11; hết trần chi phí hôm nay kèm giờ mở lại,
 * G5-15), backend không gửi thông điệp thì câu chung. */
export const rateLimitedText = (e: { message?: string }): string => {
  const m = e.message?.trim();
  return m && !/^HTTP \d+$/.test(m) ? m : RATE_LIMITED_MESSAGE;
};

const call = (name: string, args: ChatToolCall["args"], error: ChatToolError | null = null): ChatToolCall => ({
  name,
  args,
  ok: !error,
  error,
  output: error
    ? "LỖI NGUỒN DỮ LIỆU: không đọc được K8s events (mock)."
    : `Kết quả mẫu của ${name} (mock)\n- inc-7f3a9c21d0: checkoutservice, latency p99 2,4 s (nền 180 ms), 5 phút trước`,
});

/** Trả lời mẫu khi NEXT_PUBLIC_USE_MOCKS=1. Câu có "log" → trả lời một phần, kèm một tool lỗi. */
export function mockChatResponse(message: string, session_id: string): ChatResponse {
  const partial = /\blog\b/i.test(message);
  const tool_calls = partial
    ? [call("fetch_logs", { service: "checkoutservice" }), call("get_k8s_events", { service: "checkoutservice" }, "source_error")]
    : [call("list_incidents", { status: "open" }), call("get_incident", { incident_id: "inc-7f3a9c21d0" })];
  return {
    response: [
      "Đây là **câu trả lời mẫu** (chế độ mock).",
      "",
      "- Incident liên quan: `inc-7f3a9c21d0`",
      "- Chat chỉ đọc: muốn khắc phục thì mở trang incident để tạo đề xuất.",
    ].join("\n"),
    analysis: tool_calls.map((c) => c.name).join(", "),
    session_id,
    tool_calls,
    partial,
    cost_usd: 0.0031,
  };
}
