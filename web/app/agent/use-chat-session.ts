"use client";

// Một cuộc trò chuyện với agent chat chỉ đọc (G5-18, tách ra ở G5-22 để dùng cả ở trang Trợ lý AI và cột chat của trang
// incident): danh sách tin, tin đang stream (`live`, không nằm trong `messages` nên không bị lưu), gửi / dừng.
// `context` (G5-22): gửi kèm `{incident_id}` để backend nạp sẵn tóm tắt incident vào prompt.
import { useEffect, useRef, useState } from "react";

import { errorCode, errorMessage } from "@/components/states/error-state";
import { ApiError } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import type { ChatIncidentRef, ChatRequest, ChatToolCall } from "@/lib/types";

import { isRateLimited, rateLimitedText } from "./chat";
import type { StoredMessage } from "./chat-history";
import { failStream, initialStreamState, mockChatStream, reduceStream, stopStream, streamChat, type StreamState } from "./chat-stream";

export type Role = "user" | "agent" | "error";

export interface ChatMessage {
  id: number;
  role: Role;
  text: string;
  at: Date;
  toolCalls?: ChatToolCall[];
  partial?: boolean;
  costUsd?: number;
}

/** Output tool lưu trên trình duyệt (G5-36): cắt ngắn để lịch sử chat không làm đầy localStorage (~5 MB). */
export const STORED_OUTPUT_CHARS = 1500;

const trimOutput = (c: ChatToolCall): ChatToolCall =>
  c.output && c.output.length > STORED_OUTPUT_CHARS ? { ...c, output: `${c.output.slice(0, STORED_OUTPUT_CHARS)}…` } : c;

export const toStored = ({ role, text, at, toolCalls, partial, costUsd }: ChatMessage): StoredMessage => ({
  role,
  text,
  at: at.toISOString(),
  toolCalls: toolCalls?.map(trimOutput),
  partial,
  costUsd,
});
export const fromStored = (m: StoredMessage, id: number): ChatMessage => ({ ...m, id, at: new Date(m.at) });

/** ID phiên chat (32 ký tự hex). `crypto.randomUUID` chỉ có trong secure context (HTTPS / localhost); dashboard testing
 *  chạy HTTP qua IP Tailscale nên dùng `getRandomValues` (có cả khi không phải secure context). */
export const newSessionId = () => {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID().replace(/-/g, "");
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
};

export function useChatSession({ context, onSettled }: { context?: ChatIncidentRef; onSettled?: () => void } = {}) {
  const [messages, setMessagesState] = useState<ChatMessage[]>([]);
  const [sending, setSending] = useState(false);
  const [live, setLive] = useState<StreamState | null>(null);
  const [sessionId, setSessionId] = useState(newSessionId);
  const abortRef = useRef<AbortController | null>(null);
  const nextId = useRef(1);

  // Rời trang khi đang chạy: huỷ stream để backend huỷ graph.
  useEffect(() => () => abortRef.current?.abort(), []);

  /** Thay cả cuộc trò chuyện (mở lại từ lịch sử / cuộc mới). */
  const setMessages = (list: ChatMessage[]) => {
    setMessagesState(list);
    nextId.current = list.length + 1;
  };

  const push = (m: Omit<ChatMessage, "id" | "at">) =>
    setMessagesState((prev) => [...prev, { ...m, id: nextId.current++, at: new Date() }]);

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || sending) return;
    push({ role: "user", text: message });
    setSending(true);
    const body: ChatRequest = { message, session_id: sessionId, ...(context ? { context } : {}) };
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      let st = initialStreamState;
      setLive(st);
      try {
        const events = USE_MOCKS ? mockChatStream(message, sessionId, ctrl.signal) : streamChat(body, ctrl.signal);
        for await (const ev of events) {
          st = reduceStream(st, ev);
          setLive(st);
        }
      } catch (e) {
        if (!ctrl.signal.aborted) throw e; // lỗi HTTP trước khi mở stream: xử lý ở catch ngoài
        st = stopStream(st);
      }
      st = failStream(st, { code: "STREAM_ENDED", message: "Stream kết thúc sớm" }); // chỉ đổi nếu vẫn "running"
      if (st.phase === "done" && st.response) {
        push({
          role: "agent",
          text: st.response.response || "(Agent không trả lời)",
          toolCalls: st.toolCalls,
          partial: st.response.partial,
          costUsd: st.response.cost_usd,
        });
      } else if (st.phase === "stopped") {
        push({ role: "agent", text: "Đã dừng: agent chưa trả lời xong.", toolCalls: st.toolCalls });
      } else {
        const e = st.error;
        push({ role: "error", text: `Agent gặp lỗi${e ? ` (${e.code}): ${e.message}` : ""}`, toolCalls: st.toolCalls });
      }
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, "NETWORK_ERROR", "không kết nối được backend");
      push({
        role: "error",
        text: isRateLimited(err) ? rateLimitedText(err) : `Không gửi được tin nhắn (${errorCode(err)}): ${errorMessage(err)}`,
      });
    } finally {
      abortRef.current = null;
      setLive(null);
      setSending(false);
      onSettled?.();
    }
  };

  const stop = () => abortRef.current?.abort();

  return { messages, setMessages, live, sending, send, stop, sessionId, setSessionId };
}
