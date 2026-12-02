"use client";

// Trang AI Agent: chat với agent ReAct của backend (POST /api/v1/chat/stream, src/api/routes.py).
// - G5-18: đọc SSE (chat-stream.ts): chữ trạng thái theo chặng, tool call hiện ngay khi chạy xong, nút Dừng (AbortController).
//   Tin đang chạy nằm ở state `live`, KHÔNG nằm trong `messages` nên không bị lưu vào lịch sử; xong mới thêm tin cuối.
//   Backend cũ (404) tự lùi về POST /chat.
// - session_id giữ trong state, gửi lại mỗi lượt để agent nhớ ngữ cảnh (thread của checkpointer).
// - Chat CHỈ ĐỌC (G5-06): không có nút duyệt; thay đổi hệ thống chỉ qua đề xuất trên trang incident.
// - Câu trả lời render Markdown chế độ `untrusted` (không HTML thô, ảnh, link ngoài); tool đã gọi thu gọn mặc định.
// - NEXT_PUBLIC_USE_MOCKS=1: không gọi backend, trả lời mẫu sau ~0.8 s.
// - Lịch sử (cột trái / Sheet trên màn hẹp): lưu trên trình duyệt theo tài khoản (chat-history.ts) vì backend không có
//   API lịch sử. Mở lại cuộc cũ = dùng lại session_id.
import { BotIcon, HistoryIcon, LoaderCircleIcon, PlusIcon, SendHorizontalIcon, SquareIcon, UserIcon } from "lucide-react";
import Image from "next/image";
import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { formatClock } from "@/components/incident-display";
import { MarkdownLite } from "@/components/markdown-lite";
import { PageHeader } from "@/components/page-header";
import { errorCode, errorMessage } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { USE_MOCKS, useAuth } from "@/lib/auth";
import type { ChatRequest, ChatResponse, ChatToolCall } from "@/lib/types";
import { cn } from "@/lib/utils";

import { isRateLimited, mockChatResponse, RATE_LIMITED_MESSAGE, SUGGESTIONS } from "./chat";
import { AnswerMeta, PartialNotice, ToolCallList } from "./chat-details";
import {
  clearConversations,
  loadConversations,
  removeConversation,
  saveConversations,
  storageKey,
  toConversation,
  upsertConversation,
  type Conversation,
  type StoredMessage,
} from "./chat-history";
import { failStream, initialStreamState, reduceStream, stageLabel, stopStream, streamChat, type StreamState } from "./chat-stream";
import { HistoryPanel } from "./history-panel";

type Role = "user" | "agent" | "error";

interface Message {
  id: number;
  role: Role;
  text: string;
  at: Date;
  toolCalls?: ChatToolCall[];
  partial?: boolean;
  costUsd?: number;
}

const toStored = ({ role, text, at, toolCalls, partial, costUsd }: Message): StoredMessage => ({
  role,
  text,
  at: at.toISOString(),
  toolCalls,
  partial,
  costUsd,
});
const fromStored = (m: StoredMessage, id: number): Message => ({ ...m, id, at: new Date(m.at) });

/** ID phiên chat (32 ký tự hex). `crypto.randomUUID` chỉ có trong secure context (HTTPS / localhost); dashboard testing
 *  chạy HTTP qua IP Tailscale nên dùng `getRandomValues` (có cả khi không phải secure context). */
/** Icon agent (robot đeo tai nghe, nền trong suốt): avatar bên trái tin của agent; bản lớn ở màn hình chưa chat. */
const AGENT_ICON = "/brand/agent-robot-glow.png";

function AgentAvatar({ className }: { className?: string }) {
  return (
    <span className={cn("relative flex size-8 shrink-0", className)} aria-hidden>
      <Image src={AGENT_ICON} alt="" fill sizes="32px" className="object-contain" />
    </span>
  );
}

const newSessionId = () => {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID().replace(/-/g, "");
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
};

async function mockChat(message: string, session_id: string): Promise<ChatResponse> {
  await new Promise((r) => setTimeout(r, 800));
  // Gõ "/429" ở chế độ mock để xem thông báo giới hạn lượt hỏi.
  if (message === "/429") throw new ApiError(429, "RATE_LIMITED", RATE_LIMITED_MESSAGE);
  return mockChatResponse(message, session_id);
}

function Bubble({ m }: { m: Message }) {
  const mine = m.role === "user";
  const agent = m.role === "agent";
  return (
    <li className={cn("flex gap-3", mine && "flex-row-reverse")}>
      {agent ? (
        <AgentAvatar />
      ) : (
        <span
          className={cn(
            "flex size-8 shrink-0 items-center justify-center rounded-full",
            mine ? "bg-primary text-primary-foreground" : "bg-destructive/10 text-destructive",
          )}
          aria-hidden
        >
          {mine ? <UserIcon className="size-4" /> : <BotIcon className="size-4" />}
        </span>
      )}
      <div className={cn("flex max-w-[80%] min-w-0 flex-col gap-1", mine && "items-end")}>
        <div
          className={cn(
            "max-w-full rounded-2xl px-4 py-2.5 text-sm leading-relaxed break-words",
            mine && "rounded-tr-sm bg-primary whitespace-pre-wrap text-primary-foreground",
            agent && "rounded-tl-sm bg-muted text-foreground",
            m.role === "error" && "rounded-tl-sm border border-destructive/30 bg-destructive/5 whitespace-pre-wrap text-destructive",
          )}
        >
          {agent ? <MarkdownLite source={m.text} untrusted /> : m.text}
        </div>
        {m.partial ? <PartialNotice /> : null}
        <AnswerMeta time={formatClock(m.at)} toolCalls={m.toolCalls} costUsd={m.costUsd} />
      </div>
    </li>
  );
}

export function AgentChat() {
  const { user } = useAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [live, setLive] = useState<StreamState | null>(null); // tin agent đang chạy (stream)
  const abortRef = useRef<AbortController | null>(null);
  const [sessionId, setSessionId] = useState(newSessionId);
  const nextId = useRef(1);

  // ---- lịch sử (localStorage theo tài khoản) ----
  const key = storageKey(user?.username);
  const [saved, setSaved] = useState<Conversation[]>([]);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false); // Sheet trên màn hẹp

  // Đọc lịch sử khi biết tài khoản (callback hẹn giờ: không setState trực tiếp trong effect).
  useEffect(() => {
    const t = setTimeout(() => {
      setSaved(loadConversations(key));
      setLoadedKey(key);
    }, 0);
    return () => clearTimeout(t);
  }, [key]);

  // Lưu cuộc đang mở sau mỗi tin (chỉ ghi storage, không setState).
  useEffect(() => {
    if (loadedKey !== key || !messages.length) return;
    saveConversations(key, upsertConversation(loadConversations(key), toConversation(sessionId, messages.map(toStored))));
  }, [messages, sessionId, key, loadedKey]);

  // Danh sách hiển thị = đã lưu + cuộc đang mở (cập nhật ngay, không chờ đọc lại storage).
  const conversations = useMemo(
    () => (messages.length ? upsertConversation(saved, toConversation(sessionId, messages.map(toStored))) : saved),
    [saved, messages, sessionId],
  );
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending, live]);

  // Rời trang khi đang chạy: huỷ stream để backend huỷ graph.
  useEffect(() => () => abortRef.current?.abort(), []);

  const push = (m: Omit<Message, "id" | "at">) => setMessages((prev) => [...prev, { ...m, id: nextId.current++, at: new Date() }]);

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || sending) return;
    setInput("");
    push({ role: "user", text: message });
    setSending(true);
    const body: ChatRequest = { message, session_id: sessionId };
    const pushError = (err: ApiError, toolCalls?: ChatToolCall[]) =>
      push({
        role: "error",
        text: isRateLimited(err) ? RATE_LIMITED_MESSAGE : `Không gửi được tin nhắn (${errorCode(err)}): ${errorMessage(err)}`,
        toolCalls,
      });
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      if (USE_MOCKS) {
        const res = await mockChat(message, sessionId);
        push({
          role: "agent",
          text: res.response || "(Agent không trả lời)",
          toolCalls: res.tool_calls,
          partial: res.partial,
          costUsd: res.cost_usd,
        });
        return;
      }
      let st = initialStreamState;
      setLive(st);
      try {
        for await (const ev of streamChat(body, ctrl.signal)) {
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
      pushError(e instanceof ApiError ? e : new ApiError(0, "NETWORK_ERROR", "không kết nối được backend"));
    } finally {
      abortRef.current = null;
      setLive(null);
      setSending(false);
      inputRef.current?.focus();
    }
  };

  const stop = () => abortRef.current?.abort();

  const reset = () => {
    setSaved(loadConversations(key));
    setMessages([]);
    setSessionId(newSessionId());
    setInput("");
    setHistoryOpen(false);
    inputRef.current?.focus();
  };

  const openConversation = (c: Conversation) => {
    setHistoryOpen(false);
    if (sending || c.id === sessionId) return;
    setSaved(loadConversations(key)); // cuộc đang mở đã được lưu bởi effect
    setMessages(c.messages.map((m, i) => fromStored(m, i + 1)));
    nextId.current = c.messages.length + 1;
    setSessionId(c.id);
    setInput("");
  };

  const deleteConversation = (id: string) => {
    const next = removeConversation(loadConversations(key), id);
    saveConversations(key, next);
    setSaved(next);
    if (id === sessionId) {
      setMessages([]);
      setSessionId(newSessionId());
    }
  };

  const clearHistory = () => {
    clearConversations(key);
    setSaved([]);
    setMessages([]);
    setSessionId(newSessionId());
  };

  const history = (className?: string) => (
    <HistoryPanel
      conversations={conversations}
      activeId={sessionId}
      disabled={sending}
      onOpen={openConversation}
      onNew={reset}
      onDelete={deleteConversation}
      onClear={clearHistory}
      className={className}
    />
  );

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(input);
    }
  };

  return (
    <main className="flex h-[calc(100svh-var(--app-header-height))] flex-col gap-4 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Trợ lý AI"
        description={<>Hỏi đáp với agent về sự cố, dịch vụ và quy trình xử lý{USE_MOCKS ? " (dữ liệu mock)" : ""}</>}
        actions={
          <>
            <Button variant="outline" size="lg" className="bg-card lg:hidden" onClick={() => setHistoryOpen(true)}>
              <HistoryIcon aria-hidden /> Lịch sử
            </Button>
            <Button variant="outline" size="lg" className="bg-card" onClick={reset} disabled={sending || messages.length === 0}>
              <PlusIcon aria-hidden /> Cuộc trò chuyện mới
            </Button>
          </>
        }
      />

      {/* Màn hẹp: lịch sử trong Sheet trái. */}
      <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
        <SheetContent side="left" className="w-80 gap-0 p-0">
          <SheetHeader className="sr-only">
            <SheetTitle>Lịch sử trò chuyện</SheetTitle>
            <SheetDescription>Mở lại hoặc xoá các cuộc trò chuyện trước</SheetDescription>
          </SheetHeader>
          {history("h-full pt-2")}
        </SheetContent>
      </Sheet>

      <div className="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)] gap-4 lg:grid-cols-[17rem_minmax(0,1fr)]">
        {/* Desktop: cột lịch sử bên trái. */}
        <Card className="hidden min-h-0 gap-0 py-0 lg:flex">{history("h-full")}</Card>

        <Card className="min-h-0 flex-1 gap-0 py-0">
          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5 md:px-6" aria-live="polite">
            {messages.length === 0 ? (
              <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center gap-5 text-center">
                <span className="relative size-28" aria-hidden>
                  <Image src={AGENT_ICON} alt="" fill sizes="112px" priority className="object-contain" />
                </span>
                <div>
                  <h2 className="text-lg font-semibold">Bạn cần agent hỗ trợ gì?</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Agent tra cứu incident, alert, metrics, log và tài liệu vận hành. Agent chỉ đọc: muốn khắc phục thì tạo đề
                    xuất trên trang incident.
                  </p>
                </div>
                <div className="grid w-full gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void send(s)}
                      className="rounded-xl border bg-card px-3.5 py-2.5 text-left text-sm transition-colors outline-none hover:border-primary/40 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <ul className="mx-auto flex max-w-3xl flex-col gap-5">
                {messages.map((m) => (
                  <Bubble key={m.id} m={m} />
                ))}
                {sending ? (
                  <li className="flex gap-3 text-sm text-muted-foreground">
                    <AgentAvatar />
                    <div className="flex min-w-0 max-w-[80%] flex-col gap-2 pt-1.5">
                      <p className="flex items-center gap-2">
                        <LoaderCircleIcon className="size-4 shrink-0 animate-spin" aria-hidden />
                        {live ? stageLabel(live) : "Agent đang xử lý…"}
                      </p>
                      {live?.toolCalls.length ? <ToolCallList calls={live.toolCalls} /> : null}
                    </div>
                  </li>
                ) : null}
              </ul>
            )}
            <div ref={endRef} />
          </div>

          <form onSubmit={onSubmit} className="border-t p-3 md:p-4">
            <div className="mx-auto flex max-w-3xl items-end gap-2">
              <Textarea
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Nhập câu hỏi cho agent… (Enter để gửi, Shift+Enter xuống dòng)"
                aria-label="Tin nhắn cho agent"
                maxLength={5000}
                rows={1}
                className="max-h-40 min-h-11 resize-none rounded-2xl px-4 py-2.5"
                autoFocus
              />
              {live ? (
                <Button type="button" size="icon-lg" variant="outline" className="size-11 rounded-full" onClick={stop} aria-label="Dừng">
                  <SquareIcon aria-hidden />
                </Button>
              ) : (
                <Button type="submit" size="icon-lg" className="size-11 rounded-full" disabled={sending || !input.trim()} aria-label="Gửi">
                  <SendHorizontalIcon aria-hidden />
                </Button>
              )}
            </div>
          </form>
        </Card>
      </div>
    </main>
  );
}
