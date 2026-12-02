// Lõi stream của chat agent (G5-18): parser SSE, reducer trạng thái tin agent, đọc POST /chat/stream.
// Hàm thuần, chưa gắn vào giao diện. Contract event: ChatStreamEvent trong lib/types.ts (G5-17).
import { api, ApiError } from "@/lib/api";
import type { ChatRequest, ChatResponse, ChatStage, ChatStreamEvent, ChatToolCall } from "@/lib/types";

import { mockChatResponse, RATE_LIMITED_MESSAGE } from "./chat";

const EVENT_NAMES: ReadonlySet<string> = new Set(["start", "status", "tool_call", "final", "error"]);

/** Một khối SSE (đã tách theo dòng trống) -> event; null nếu là comment `: ping`, thiếu data, JSON hỏng hoặc event lạ. */
function parseBlock(block: string): ChatStreamEvent | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const i = line.indexOf(":");
    const field = i === -1 ? line : line.slice(0, i);
    const value = i === -1 ? "" : line.slice(i + 1).replace(/^ /, "");
    if (field === "event") name = value;
    else if (field === "data") data.push(value);
  }
  if (!EVENT_NAMES.has(name) || data.length === 0) return null;
  try {
    return { event: name, data: JSON.parse(data.join("\n")) } as ChatStreamEvent;
  } catch {
    return null;
  }
}

/**
 * Nạp thêm một chunk vào buffer. Event có thể bị cắt giữa hai chunk, nên phần chưa đủ `\n\n` ở cuối
 * được trả về trong `rest` để ghép với chunk sau.
 */
export function parseSseChunk(buffer: string, chunk: string): { events: ChatStreamEvent[]; rest: string } {
  const parts = (buffer + chunk).replace(/\r\n?/g, "\n").split("\n\n");
  const rest = parts.pop() ?? "";
  const events: ChatStreamEvent[] = [];
  for (const part of parts) {
    const ev = parseBlock(part);
    if (ev) events.push(ev);
  }
  return { events, rest };
}

// ---------- trạng thái tin agent đang chạy ----------

export interface StreamState {
  phase: "running" | "done" | "error" | "stopped";
  sessionId: string | null;
  stage: ChatStage | null;
  iteration: number;
  /** Tên tool sắp chạy (chỉ có khi stage = "act"). */
  tools: string[];
  /** Tool đã chạy xong, theo thứ tự tới; giữ lại cả khi lỗi hoặc dừng. */
  toolCalls: ChatToolCall[];
  response: ChatResponse | null;
  error: { code: string; message: string } | null;
}

export const initialStreamState: StreamState = {
  phase: "running",
  sessionId: null,
  stage: null,
  iteration: 0,
  tools: [],
  toolCalls: [],
  response: null,
  error: null,
};

export function reduceStream(state: StreamState, ev: ChatStreamEvent): StreamState {
  if (state.phase !== "running") return state; // sau final / error / dừng thì bỏ qua event muộn
  switch (ev.event) {
    case "start":
      return { ...state, sessionId: ev.data.session_id };
    case "status":
      return { ...state, stage: ev.data.stage, iteration: ev.data.iteration, tools: ev.data.tools ?? [] };
    case "tool_call":
      return { ...state, toolCalls: [...state.toolCalls, ev.data] };
    case "final":
      return {
        ...state,
        phase: "done",
        sessionId: ev.data.session_id || state.sessionId,
        // body final là bản đầy đủ; nếu thiếu thì giữ các tool đã nhận
        toolCalls: ev.data.tool_calls?.length ? ev.data.tool_calls : state.toolCalls,
        response: ev.data,
      };
    case "error":
      return { ...state, phase: "error", error: ev.data };
  }
}

/** Lỗi ngoài stream (mất kết nối, HTTP lỗi): giữ các tool đã nhận. */
export const failStream = (state: StreamState, error: { code: string; message: string }): StreamState =>
  state.phase === "running" ? { ...state, phase: "error", error } : state;

/** Người dùng bấm Dừng: giữ các tool đã nhận. */
export const stopStream = (state: StreamState): StreamState =>
  state.phase === "running" ? { ...state, phase: "stopped" } : state;

const STAGE_LABEL: Record<ChatStage, string> = {
  guardrail: "Đang kiểm tra yêu cầu…",
  reason: "Đang suy luận…",
  act: "Đang gọi tool…",
  finalize: "Đang tổng hợp câu trả lời…",
};

/** Chữ trạng thái thay cho spinner; vòng thứ 2 trở đi kèm số vòng. */
export function stageLabel(state: Pick<StreamState, "stage" | "iteration" | "tools">): string {
  if (!state.stage) return "Agent đang xử lý…";
  const base = STAGE_LABEL[state.stage];
  if (state.stage === "act" && state.tools.length) {
    const named = `Đang gọi tool: ${state.tools.join(", ")}…`;
    return state.iteration > 1 ? `${named.slice(0, -1)} (vòng ${state.iteration})…` : named;
  }
  return state.iteration > 1 ? `${base.slice(0, -1)} (vòng ${state.iteration})…` : base;
}

// ---------- đọc stream ----------

const STREAM_PATH = "/api/v1/chat/stream";

type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

const isAbort = (e: unknown): boolean => e instanceof DOMException && e.name === "AbortError";

/**
 * Gọi POST /chat/stream và phát từng event. Quy ước:
 * - HTTP lỗi trước khi mở stream (401, 422, 429): ném ApiError như `api()`.
 * - 404 (backend cũ chưa có endpoint): fallback POST /chat, phát một event `final`.
 * - Stream đứt giữa chừng hoặc kết thúc không có final / error: phát event `error` (NETWORK_ERROR / STREAM_ENDED).
 * - Abort: ném AbortError để nơi gọi chuyển sang trạng thái dừng.
 */
export async function* streamChat(
  body: ChatRequest,
  signal?: AbortSignal,
  fetchImpl: FetchLike = fetch,
): AsyncGenerator<ChatStreamEvent> {
  const res = await fetchImpl(STREAM_PATH, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });

  if (res.status === 404) {
    const data = await api<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(body), signal });
    yield { event: "final", data };
    return;
  }
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string } } | null;
    throw new ApiError(res.status, err?.error?.code ?? `HTTP_${res.status}`, err?.error?.message ?? `HTTP ${res.status}`);
  }
  if (!res.body) {
    yield { event: "error", data: { code: "STREAM_ENDED", message: "Backend không trả stream" } };
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const parsed = parseSseChunk(buffer, decoder.decode(value, { stream: true }));
      buffer = parsed.rest;
      for (const ev of parsed.events) {
        yield ev;
        if (ev.event === "final" || ev.event === "error") finished = true;
      }
      if (finished) return;
    }
    // Phần còn lại trong buffer khi stream đóng (server không gửi dòng trống cuối)
    for (const ev of parseSseChunk(buffer, "\n\n").events) {
      yield ev;
      if (ev.event === "final" || ev.event === "error") finished = true;
    }
  } catch (e) {
    if (isAbort(e) || signal?.aborted) throw e;
    yield { event: "error", data: { code: "NETWORK_ERROR", message: "Mất kết nối giữa chừng" } };
    return;
  } finally {
    reader.cancel().catch(() => undefined);
  }
  if (!finished) yield { event: "error", data: { code: "STREAM_ENDED", message: "Stream kết thúc sớm" } };
}

// ---------- mock (NEXT_PUBLIC_USE_MOCKS=1) ----------

const abortError = () => new DOMException("aborted", "AbortError");

const wait = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    if (signal?.aborted) return reject(abortError());
    const t = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(t);
      reject(abortError());
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });

/**
 * Giả lập stream của backend để xem giao diện khi mock: chặng → tool_call → chặng → final, mỗi event cách `delayMs`.
 * Gõ "/429" để thấy thông báo giới hạn lượt hỏi (ném ApiError trước khi mở stream); gõ "/error" để thấy lỗi giữa chừng
 * (một tool đã chạy rồi event `error`). Câu có "log" → trả lời một phần, kèm một tool lỗi (như mockChatResponse).
 */
export async function* mockChatStream(
  message: string,
  session_id: string,
  signal?: AbortSignal,
  delayMs = 700,
): AsyncGenerator<ChatStreamEvent> {
  if (message === "/429") throw new ApiError(429, "RATE_LIMITED", RATE_LIMITED_MESSAGE);
  const res = mockChatResponse(message, session_id);
  const [first, ...rest] = res.tool_calls;
  yield { event: "start", data: { session_id } };
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "guardrail", iteration: 1, tools: [] } };
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "reason", iteration: 1, tools: [] } };
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "act", iteration: 1, tools: [first.name] } };
  await wait(delayMs, signal);
  yield { event: "tool_call", data: first };
  if (message === "/error") {
    await wait(delayMs, signal);
    yield { event: "error", data: { code: "LLM_FAILED", message: "Mock: lỗi giữa chừng" } };
    return;
  }
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "reason", iteration: 2, tools: [] } };
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "act", iteration: 2, tools: rest.map((c) => c.name) } };
  for (const c of rest) {
    await wait(delayMs, signal);
    yield { event: "tool_call", data: c };
  }
  await wait(delayMs, signal);
  yield { event: "status", data: { stage: "finalize", iteration: 2, tools: [] } };
  await wait(delayMs, signal);
  yield { event: "final", data: res };
}
