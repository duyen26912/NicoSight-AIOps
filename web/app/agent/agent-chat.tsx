"use client";

// Trang AI Agent: chat với agent ReAct của backend (POST /api/v1/chat, src/api/routes.py).
// - session_id giữ trong state, gửi lại mỗi lượt để agent nhớ ngữ cảnh (thread của checkpointer).
// - Agent dừng ở HITL interrupt (phản hồi bắt đầu bằng "[CẦN PHÊ DUYỆT]") → hiện nút Duyệt / Từ chối CHO TEAM LEAD,
//   gọi POST /api/v1/chat/resume với resume = "approve" | "reject". Backend route này chưa kiểm đăng nhập / vai trò
//   (gap backend, đã báo) nên giao diện ẩn nút với vai trò khác; lỗi khi gửi thì giữ nút để thử lại.
// - "analysis" (tóm tắt tool trace) hiện dạng thu gọn dưới câu trả lời.
// - NEXT_PUBLIC_USE_MOCKS=1: không gọi backend, trả lời mẫu sau ~0.8 s.
// - Lịch sử (cột trái / Sheet trên màn hẹp): lưu trên trình duyệt theo tài khoản (chat-history.ts) vì backend không có
//   API lịch sử. Mở lại cuộc cũ = dùng lại session_id. Yêu cầu phê duyệt của cuộc mở lại từ lịch sử KHÔNG hiện nút
//   (thread agent có thể đã mất khi backend khởi động lại) — chỉ cuộc phát sinh yêu cầu trong lần mở trang này mới duyệt được.
import { BotIcon, CheckIcon, ChevronDownIcon, HistoryIcon, LoaderCircleIcon, PlusIcon, SendHorizontalIcon, UserIcon, XIcon } from "lucide-react";
import Image from "next/image";
import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { formatClock } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { errorCode, errorMessage } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import { USE_MOCKS, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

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
import { HistoryPanel } from "./history-panel";

interface ChatResponse {
  response: string;
  analysis: string;
  session_id: string;
}

type Role = "user" | "agent" | "error";

interface Message {
  id: number;
  role: Role;
  text: string;
  analysis?: string;
  at: Date;
  /** Agent đang chờ phê duyệt hành động rủi ro (HITL). */
  needsApproval?: boolean;
}

const APPROVAL_PREFIX = "[CẦN PHÊ DUYỆT]";

const toStored = (m: Message): StoredMessage => ({
  role: m.role,
  text: m.text,
  analysis: m.analysis,
  at: m.at.toISOString(),
  needsApproval: m.needsApproval,
});
const fromStored = (m: StoredMessage, id: number): Message => ({ ...m, id, at: new Date(m.at) });

const SUGGESTIONS = [
  "Tóm tắt các incident đang mở",
  "Vì sao productcatalogservice bị chậm?",
  "Đề xuất cách xử lý khi CPU của cartservice tăng cao",
  "Giải thích quy trình phê duyệt đề xuất khắc phục",
];

/** ID phiên chat (32 ký tự hex). `crypto.randomUUID` chỉ có trong secure context (HTTPS / localhost); dashboard testing
 *  chạy HTTP qua IP Tailscale nên dùng `getRandomValues` (có cả khi không phải secure context). */
/** Icon agent (robot 3D, nền trong suốt): avatar bên trái tin của agent; bản lớn ở màn hình chưa chat. */
const AGENT_ICON = "/brand/agent-robot-blue.png";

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

async function mockChat(message: string, session_id: string, resume?: string): Promise<ChatResponse> {
  await new Promise((r) => setTimeout(r, 800));
  if (resume) {
    return {
      response: resume === "approve" ? "Đã thực hiện hành động sau khi được phê duyệt (dữ liệu mock)." : "Đã huỷ hành động theo yêu cầu (dữ liệu mock).",
      analysis: "",
      session_id,
    };
  }
  if (/khởi động lại|restart|rollback/i.test(message)) {
    return { response: `${APPROVAL_PREFIX} restart deployment cartservice (namespace demo)`, analysis: "HITL interrupt", session_id };
  }
  return {
    response: `Đây là câu trả lời mẫu cho: "${message}". Khi chạy với backend thật, agent sẽ tra cứu knowledge base và các công cụ để trả lời.`,
    analysis: "search_knowledge({'query': '…'}) -> 3 tài liệu liên quan",
    session_id,
  };
}

function Bubble({
  m,
  onDecide,
  deciding,
  canDecide,
  stale = false,
}: {
  m: Message;
  onDecide: (resume: "approve" | "reject") => void;
  deciding: boolean;
  /** Chỉ Team Lead: POST /chat/resume ở backend CHƯA kiểm đăng nhập / vai trò, nên giao diện phải chặn. */
  canDecide: boolean;
  /** Yêu cầu phê duyệt mở lại từ lịch sử (không phát sinh trong lần mở trang này): không cho duyệt. */
  stale?: boolean;
}) {
  const [showTrace, setShowTrace] = useState(false);
  const mine = m.role === "user";
  return (
    <li className={cn("flex gap-3", mine && "flex-row-reverse")}>
      {m.role === "agent" ? (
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
            "rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap",
            mine && "rounded-tr-sm bg-primary text-primary-foreground",
            m.role === "agent" && "rounded-tl-sm bg-muted text-foreground",
            m.role === "error" && "rounded-tl-sm border border-destructive/30 bg-destructive/5 text-destructive",
          )}
        >
          {m.text}
        </div>
        {m.needsApproval && stale ? (
          <p className="px-1 text-xs text-muted-foreground">
            Yêu cầu phê duyệt từ phiên trước, không còn duyệt được ở đây. Gửi lại yêu cầu để agent hỏi duyệt lại.
          </p>
        ) : null}
        {m.needsApproval && !stale && !canDecide ? (
          <p className="px-1 text-xs text-muted-foreground">Chỉ Team Lead được duyệt hành động rủi ro của agent.</p>
        ) : null}
        {m.needsApproval && !stale && canDecide ? (
          <div className="flex gap-2">
            <Button size="sm" onClick={() => onDecide("approve")} disabled={deciding}>
              <CheckIcon aria-hidden /> Duyệt
            </Button>
            <Button size="sm" variant="outline" onClick={() => onDecide("reject")} disabled={deciding}>
              <XIcon aria-hidden /> Từ chối
            </Button>
          </div>
        ) : null}
        <div className="flex items-center gap-2 px-1 text-xs text-muted-foreground">
          <span>{formatClock(m.at)}</span>
          {m.analysis && !m.needsApproval ? (
            <button
              type="button"
              onClick={() => setShowTrace((v) => !v)}
              className="inline-flex items-center gap-0.5 rounded hover:text-foreground"
              aria-expanded={showTrace}
            >
              Các bước agent <ChevronDownIcon className={cn("size-3.5 transition-transform", showTrace && "rotate-180")} aria-hidden />
            </button>
          ) : null}
        </div>
        {showTrace && m.analysis ? (
          <pre className="max-w-full overflow-x-auto rounded-lg bg-muted/60 p-2.5 font-mono text-xs whitespace-pre-wrap text-muted-foreground">
            {m.analysis.split("; ").join("\n")}
          </pre>
        ) : null}
      </div>
    </li>
  );
}

export function AgentChat() {
  const { user } = useAuth();
  const isLead = user?.role === "lead";
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [sessionId, setSessionId] = useState(newSessionId);
  const nextId = useRef(1);

  // ---- lịch sử (localStorage theo tài khoản) ----
  const key = storageKey(user?.username);
  const [saved, setSaved] = useState<Conversation[]>([]);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false); // Sheet trên màn hẹp
  /** Các phiên có yêu cầu phê duyệt phát sinh trong lần mở trang này (duyệt được). */
  const [liveApprovals, setLiveApprovals] = useState<ReadonlySet<string>>(() => new Set());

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
  }, [messages, sending]);

  const push = (m: Omit<Message, "id" | "at">) => setMessages((prev) => [...prev, { ...m, id: nextId.current++, at: new Date() }]);

  const handle = async (call: () => Promise<ChatResponse>, onSuccess?: () => void) => {
    setSending(true);
    try {
      const res = await call();
      onSuccess?.();
      const needsApproval = res.response.startsWith(APPROVAL_PREFIX);
      if (needsApproval) setLiveApprovals((prev) => new Set(prev).add(sessionId));
      push({
        role: "agent",
        text: needsApproval ? `Agent cần phê duyệt trước khi thực hiện: ${res.response.slice(APPROVAL_PREFIX.length).split(". POST")[0].trim()}` : res.response || "(Agent không trả lời)",
        analysis: res.analysis,
        needsApproval,
      });
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, "NETWORK_ERROR", "không kết nối được backend");
      push({ role: "error", text: `Không gửi được tin nhắn (${errorCode(err)}): ${errorMessage(err)}` });
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  };

  const send = (text: string) => {
    const message = text.trim();
    if (!message || sending) return;
    setInput("");
    push({ role: "user", text: message });
    void handle(() =>
      USE_MOCKS
        ? mockChat(message, sessionId)
        : api<ChatResponse>("/chat", { method: "POST", body: JSON.stringify({ message, session_id: sessionId }) }),
    );
  };

  const decide = (resume: "approve" | "reject") => {
    if (sending || !isLead || !liveApprovals.has(sessionId)) return;
    // Ghi lại lựa chọn như một lượt của người dùng. Nút ở tin đang chờ CHỈ bỏ khi backend nhận lệnh; lỗi (500 / mất
    // mạng) thì nút còn nguyên để thử lại — thread LangGraph vẫn đang dừng ở interrupt.
    push({ role: "user", text: resume === "approve" ? "Duyệt" : "Từ chối" });
    void handle(
      () =>
        USE_MOCKS
          ? mockChat("", sessionId, resume)
          : api<ChatResponse>("/chat/resume", { method: "POST", body: JSON.stringify({ session_id: sessionId, resume }) }),
      () => setMessages((prev) => prev.map((m) => (m.needsApproval ? { ...m, needsApproval: false } : m))),
    );
  };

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
    send(input);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(input);
    }
  };

  return (
    <main className="flex h-[calc(100svh-var(--app-header-height))] flex-col gap-4 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="AI Agent"
        description={<>Hỏi đáp với agent về sự cố, dịch vụ và quy trình xử lý{USE_MOCKS ? " · dữ liệu mock" : ""}</>}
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
                <span className="relative size-28 drop-shadow-[0_10px_24px_rgb(37_99_235/0.25)]" aria-hidden>
                  <Image src={AGENT_ICON} alt="" fill sizes="112px" priority className="object-contain" />
                </span>
                <div>
                  <h2 className="text-lg font-semibold">Bạn cần agent hỗ trợ gì?</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Agent có thể tra cứu tài liệu vận hành và đề xuất hành động. Hành động rủi ro luôn cần bạn duyệt trước.
                  </p>
                </div>
                <div className="grid w-full gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => send(s)}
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
                  <Bubble
                    key={m.id}
                    m={m}
                    onDecide={decide}
                    deciding={sending}
                    canDecide={isLead}
                    stale={!liveApprovals.has(sessionId)}
                  />
                ))}
                {sending ? (
                  <li className="flex items-center gap-3 text-sm text-muted-foreground">
                    <AgentAvatar />
                    <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />
                    Agent đang xử lý…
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
              <Button type="submit" size="icon-lg" className="size-11 rounded-full" disabled={sending || !input.trim()} aria-label="Gửi">
                <SendHorizontalIcon aria-hidden />
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </main>
  );
}
