"use client";

// Khung chat nổi bên phải trang incident (G5-22): cùng agent chat chỉ đọc của trang Trợ lý AI, gửi kèm `context.incident_id`
// để backend nạp sẵn tóm tắt incident vào prompt (hỏi "incident này" là đủ, không phải dán ID).
// - Một phiên đang mở cho mỗi (tài khoản, incident), lưu trên trình duyệt (localStorage): mở lại trang là tiếp tục cuộc cũ.
//   Các cuộc trước của incident xem lại ở nút Lịch sử (cùng chat-history.ts / HistoryPanel với trang Trợ lý AI).
// - Chip gợi ý theo trạng thái incident (overview.ts `chatChips`).
// - ID bằng chứng `[m-1]` trong câu trả lời → nút dưới câu trả lời; bấm thì cuộn tới bằng chứng đó trên trang và tô sáng.
import {
  ChevronRightIcon,
  FileSearchIcon,
  FileTextIcon,
  HistoryIcon,
  LightbulbIcon,
  Maximize2Icon,
  MessageSquareIcon,
  MessageSquarePlusIcon,
  Minimize2Icon,
  ScrollTextIcon,
  SendIcon,
  SparklesIcon,
  SquareIcon,
  XIcon,
  type LucideIcon,
} from "lucide-react";
import Image from "next/image";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import type { IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import {
  clearConversations,
  loadConversations,
  removeConversation,
  saveConversations,
  toConversation,
  upsertConversation,
  type Conversation,
  type StoredMessage,
} from "@/app/agent/chat-history";
import { AGENT_ICON, Bubble, LiveBubble } from "@/app/agent/chat-ui";
import { HistoryPanel } from "@/app/agent/history-panel";
import { fromStored, newSessionId, toStored, useChatSession } from "@/app/agent/use-chat-session";

import { chatChips, citedEvidence, incidentChatKey } from "./overview";

const MAX_STORED = 60; // tin gần nhất giữ lại cho mỗi incident

interface StoredSession {
  sessionId: string;
  messages: StoredMessage[];
}

function load(key: string): StoredSession | null {
  try {
    const raw = window.localStorage.getItem(key);
    const v = raw ? (JSON.parse(raw) as StoredSession) : null;
    return v && typeof v.sessionId === "string" && Array.isArray(v.messages) ? v : null;
  } catch {
    return null;
  }
}

function save(key: string, v: StoredSession | null) {
  try {
    if (v) window.localStorage.setItem(key, JSON.stringify(v));
    else window.localStorage.removeItem(key);
  } catch {
    // storage đầy / bị chặn: chat vẫn chạy, chỉ không nhớ qua lần tải trang
  }
}

/** Icon minh hoạ cho câu gợi ý, theo nội dung câu (overview.ts `chatChips`). */
const CHIP_ICONS: [RegExp, LucideIcon][] = [
  [/^Log|Golden signals|K8s event/i, ScrollTextIcon],
  [/tương tự/i, HistoryIcon],
  [/Bằng chứng|Vì sao/i, FileSearchIcon],
  [/Tóm tắt|Alert/i, FileTextIcon],
  [/Nên làm|ảnh hưởng/i, LightbulbIcon],
];
const chipIcon = (text: string) => CHIP_ICONS.find(([re]) => re.test(text))?.[1] ?? MessageSquareIcon;

export function IncidentChat({
  incident,
  onCite,
  onClose,
  expanded = false,
  onToggleExpand,
  question = null,
  className,
}: {
  incident: IncidentDetail;
  onCite: (evidenceId: string) => void;
  onClose?: () => void;
  /** Khung đang phóng to; nút phóng to chỉ hiện từ lg (hẹp hơn khung đã gần kín màn hình). */
  expanded?: boolean;
  onToggleExpand?: () => void;
  /** Câu hỏi gửi từ ô hỏi nhanh đầu trang (G5-33); `id` đổi mỗi lần hỏi để gửi lại được cùng một câu. */
  question?: { id: number; text: string } | null;
  className?: string;
}) {
  const { user } = useAuth();
  const key = incidentChatKey(user?.username, incident.id);
  const [input, setInput] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const { messages, setMessages, live, sending, send, stop, sessionId, setSessionId } = useChatSession({
    context: { incident_id: incident.id },
    onSettled: () => inputRef.current?.focus(),
  });
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const historyKey = `${key}.history`;
  const [saved, setSaved] = useState<Conversation[]>([]);
  const [showHistory, setShowHistory] = useState(false);

  // Mở lại phiên của (tài khoản, incident) — callback hẹn giờ: không setState trực tiếp trong effect.
  useEffect(() => {
    const t = setTimeout(() => {
      const stored = load(key);
      setMessages(stored ? stored.messages.map((m, i) => fromStored(m, i + 1)) : []);
      setSessionId(stored?.sessionId ?? newSessionId());
      setSaved(loadConversations(historyKey));
      setLoadedKey(key);
    }, 0);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ đọc lại khi đổi tài khoản / incident
  }, [key]);

  useEffect(() => {
    if (loadedKey !== key || !messages.length) return;
    const stored = messages.slice(-MAX_STORED).map(toStored);
    save(key, { sessionId, messages: stored });
    saveConversations(historyKey, upsertConversation(loadConversations(historyKey), toConversation(sessionId, stored)));
  }, [messages, sessionId, key, historyKey, loadedKey]);

  // Danh sách lịch sử = đã lưu + cuộc đang mở (cập nhật ngay, không chờ đọc lại storage).
  const conversations = useMemo(
    () => (messages.length ? upsertConversation(saved, toConversation(sessionId, messages.map(toStored))) : saved),
    [saved, messages, sessionId],
  );

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending, live]);

  const ask = (text: string) => {
    if (!text.trim() || sending) return;
    setInput("");
    void send(text);
  };

  // Ô hỏi nhanh (G5-33): gửi sau khi phiên của incident đã nạp xong; đang trả lời câu khác thì để sẵn vào ô nhập.
  const askedId = useRef<number | null>(null);
  useEffect(() => {
    if (!question || askedId.current === question.id || loadedKey !== key) return;
    const t = setTimeout(() => {
      askedId.current = question.id; // đặt trong callback: effect chạy lại trước khi hẹn giờ chạy thì không mất câu hỏi
      if (sending) setInput(question.text);
      else void send(question.text);
    }, 0);
    return () => clearTimeout(t);
  }, [question, loadedKey, key, sending, send]);

  const focusInput = () => setTimeout(() => inputRef.current?.focus(), 0); // ô nhập vừa hiện lại sau khi đóng lịch sử

  const reset = () => {
    save(key, null);
    setSaved(loadConversations(historyKey));
    setMessages([]);
    setSessionId(newSessionId());
    setInput("");
    setShowHistory(false);
    focusInput();
  };

  const openConversation = (c: Conversation) => {
    setShowHistory(false);
    if (sending || c.id === sessionId) return;
    setSaved(loadConversations(historyKey));
    setMessages(c.messages.map((m, i) => fromStored(m, i + 1)));
    setSessionId(c.id);
    setInput("");
    focusInput();
  };

  const deleteConversation = (id: string) => {
    const next = removeConversation(loadConversations(historyKey), id);
    saveConversations(historyKey, next);
    setSaved(next);
    if (id === sessionId) {
      save(key, null);
      setMessages([]);
      setSessionId(newSessionId());
    }
  };

  const clearHistory = () => {
    clearConversations(historyKey);
    save(key, null);
    setSaved([]);
    setMessages([]);
    setSessionId(newSessionId());
  };

  const evidenceIds = incident.rca?.evidence.map((e) => e.id) ?? [];
  const chips = chatChips(incident);

  return (
    <section aria-label="Trợ lý AI cho incident này" className={cn("flex min-h-0 flex-col bg-card", className)}>
      <header className="flex shrink-0 items-center gap-3 border-b px-4 py-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary" aria-hidden>
          <SparklesIcon className="size-4.5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold text-foreground">Trợ lý AI</h2>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground" title={`Mỗi câu hỏi gửi kèm ngữ cảnh incident ${incident.id}`}>
            <span className="size-1.5 shrink-0 rounded-full bg-success" aria-hidden />
            <span className="truncate">
              Ngữ cảnh: <span className="font-mono">{incident.id}</span>
            </span>
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          <Button variant="ghost" size="icon-sm" onClick={reset} disabled={sending || !messages.length} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">
            <MessageSquarePlusIcon aria-hidden />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => {
              if (!showHistory) setSaved(loadConversations(historyKey));
              setShowHistory(!showHistory);
            }}
            aria-pressed={showHistory}
            aria-label="Lịch sử trò chuyện"
            title="Lịch sử trò chuyện"
            className="aria-pressed:bg-primary/10 aria-pressed:text-primary"
          >
            <HistoryIcon aria-hidden />
          </Button>
          {onToggleExpand ? (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onToggleExpand}
              aria-label={expanded ? "Thu nhỏ khung chat" : "Phóng to khung chat"}
              title={expanded ? "Thu nhỏ" : "Phóng to"}
              className="hidden lg:inline-flex"
            >
              {expanded ? <Minimize2Icon aria-hidden /> : <Maximize2Icon aria-hidden />}
            </Button>
          ) : null}
          {onClose ? (
            <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Đóng trợ lý AI" title="Đóng">
              <XIcon aria-hidden />
            </Button>
          ) : null}
        </div>
      </header>

      {showHistory ? (
        <HistoryPanel
          conversations={conversations}
          activeId={sessionId}
          disabled={sending}
          onOpen={openConversation}
          onNew={reset}
          onDelete={deleteConversation}
          onClear={clearHistory}
          className="flex-1"
        />
      ) : null}

      <div className={cn("min-h-0 flex-1 overflow-y-auto px-4 py-4", showHistory && "hidden")} aria-live="polite">
        {messages.length === 0 && !sending ? (
          <div className="mx-auto flex max-w-xl flex-col gap-5">
            <div className="flex flex-col items-center gap-2 pt-4 text-center">
              <span className="relative size-20" aria-hidden>
                <Image src={AGENT_ICON} alt="" fill sizes="80px" className="object-contain" />
              </span>
              <h3 className="text-base font-semibold text-foreground">Tôi có thể giúp gì cho bạn?</h3>
              <p className="max-w-sm text-sm text-muted-foreground">
                Agent đã có sẵn alert, kết luận, bằng chứng và đề xuất của incident này. Agent chỉ đọc; khắc phục qua đề xuất
                + Team Lead duyệt.
              </p>
            </div>
            <ul className="flex flex-col gap-2">
              {chips.map((c) => {
                const Icon = chipIcon(c);
                return (
                  <li key={c}>
                    <button
                      type="button"
                      onClick={() => ask(c)}
                      className="group flex w-full items-center gap-3 rounded-xl border bg-card px-3 py-2.5 text-left text-sm text-foreground transition-colors outline-none hover:border-primary/40 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50"
                    >
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary" aria-hidden>
                        <Icon className="size-4" />
                      </span>
                      <span className="min-w-0 flex-1 wrap-break-word">{c}</span>
                      <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground transition-colors group-hover:text-primary" aria-hidden />
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ) : (
          <ul className="flex flex-col gap-4">
            {messages.map((m) => {
              const cited = m.role === "agent" ? citedEvidence(m.text, evidenceIds) : [];
              return (
                <Bubble
                  key={m.id}
                  m={m}
                  compact
                  plain
                  footer={
                    cited.length ? (
                      <div className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
                        Xem bằng chứng:
                        {cited.map((id) => (
                          <button
                            key={id}
                            type="button"
                            onClick={() => onCite(id)}
                            className="rounded bg-muted px-1.5 py-0.5 font-mono font-semibold text-foreground hover:bg-primary/10 hover:text-primary"
                          >
                            {id}
                          </button>
                        ))}
                      </div>
                    ) : null
                  }
                />
              );
            })}
            {sending ? <LiveBubble live={live} compact plain /> : null}
          </ul>
        )}
        <div ref={endRef} />
      </div>

      <AskComposer
        value={input}
        onChange={setInput}
        onSend={() => ask(input)}
        onStop={stop}
        running={!!live}
        sending={sending}
        inputRef={inputRef}
        className={cn(showHistory && "hidden")}
      />
    </section>
  );
}

/**
 * Ô nhập của khung chat, cùng kiểu với ô hỏi nhanh đáy trang ở chế độ NicoSight (`QuickAsk`, G5-36): card bo tròn có
 * bóng, ô biểu tượng Sparkles, nút "Hỏi". Khác QuickAsk: textarea tự giãn (Enter gửi, Shift+Enter xuống dòng) và nút
 * "Dừng" khi agent đang trả lời.
 */
function AskComposer({
  value,
  onChange,
  onSend,
  onStop,
  running,
  sending,
  inputRef,
  className,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop: () => void;
  running: boolean;
  sending: boolean;
  inputRef?: Ref<HTMLTextAreaElement>;
  className?: string;
}) {
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      onSend();
    }
  };
  return (
    <div className={cn("shrink-0 p-3", className)}>
      <form
        className="flex items-end gap-2 rounded-2xl border bg-card p-3 shadow-lg"
        onSubmit={(e) => {
          e.preventDefault();
          onSend();
        }}
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary" aria-hidden>
          <SparklesIcon className="size-4.5" />
        </span>
        <textarea
          ref={inputRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Hỏi NicoSight về incident này…"
          aria-label="Hỏi NicoSight về incident này"
          maxLength={5000}
          rows={1}
          className="field-sizing-content max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent py-2 text-sm outline-none placeholder:text-muted-foreground"
        />
        {running ? (
          <Button type="button" variant="outline" size="sm" className="mb-0.5" onClick={onStop}>
            <SquareIcon aria-hidden />
            Dừng
          </Button>
        ) : (
          <Button type="submit" size="sm" className="mb-0.5" disabled={sending || !value.trim()}>
            <SendIcon aria-hidden />
            Hỏi
          </Button>
        )}
      </form>
    </div>
  );
}
