"use client";

// Cột chat bên phải trang incident (G5-22): cùng agent chat chỉ đọc của trang Trợ lý AI, gửi kèm `context.incident_id`
// để backend nạp sẵn tóm tắt incident vào prompt (hỏi "incident này" là đủ, không phải dán ID).
// - Một phiên cho mỗi (tài khoản, incident), lưu trên trình duyệt (localStorage): mở lại trang là tiếp tục cuộc cũ.
// - Chip gợi ý theo trạng thái incident (overview.ts `chatChips`).
// - ID bằng chứng `[m-1]` trong câu trả lời → nút dưới câu trả lời; bấm thì cuộn tới bằng chứng đó trên trang và tô sáng.
import { PlusIcon, SparklesIcon, XIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import type { IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import type { StoredMessage } from "@/app/agent/chat-history";
import { Bubble, Composer, LiveBubble } from "@/app/agent/chat-ui";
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

export function IncidentChat({
  incident,
  onCite,
  onClose,
  className,
}: {
  incident: IncidentDetail;
  onCite: (evidenceId: string) => void;
  onClose?: () => void;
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

  // Mở lại phiên của (tài khoản, incident) — callback hẹn giờ: không setState trực tiếp trong effect.
  useEffect(() => {
    const t = setTimeout(() => {
      const stored = load(key);
      setMessages(stored ? stored.messages.map((m, i) => fromStored(m, i + 1)) : []);
      setSessionId(stored?.sessionId ?? newSessionId());
      setLoadedKey(key);
    }, 0);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ đọc lại khi đổi tài khoản / incident
  }, [key]);

  useEffect(() => {
    if (loadedKey !== key || !messages.length) return;
    save(key, { sessionId, messages: messages.slice(-MAX_STORED).map(toStored) });
  }, [messages, sessionId, key, loadedKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending, live]);

  const ask = (text: string) => {
    if (!text.trim() || sending) return;
    setInput("");
    void send(text);
  };

  const reset = () => {
    save(key, null);
    setMessages([]);
    setSessionId(newSessionId());
    setInput("");
    inputRef.current?.focus();
  };

  const evidenceIds = incident.rca?.evidence.map((e) => e.id) ?? [];
  const chips = chatChips(incident);

  return (
    <section aria-label="Trợ lý AI cho incident này" className={cn("flex min-h-0 flex-col bg-card", className)}>
      <header className="flex shrink-0 items-center gap-2 border-b px-4 py-3">
        <SparklesIcon className="size-4 text-primary" aria-hidden />
        <h2 className="text-sm font-semibold">Trợ lý AI</h2>
        <span className="truncate text-xs text-muted-foreground">· đã biết incident này</span>
        <div className="ml-auto flex items-center gap-1">
          <Button variant="ghost" size="icon-sm" onClick={reset} disabled={sending || !messages.length} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">
            <PlusIcon aria-hidden />
          </Button>
          {onClose ? (
            <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Thu gọn trợ lý AI" title="Thu gọn">
              <XIcon aria-hidden />
            </Button>
          ) : null}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-4" aria-live="polite">
        {messages.length === 0 && !sending ? (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              Hỏi về incident này: agent đã có sẵn alert, kết luận, bằng chứng và đề xuất, đọc thêm metrics / log / K8s khi cần.
              Agent chỉ đọc; khắc phục qua đề xuất + Team Lead duyệt.
            </p>
            <div className="flex flex-col gap-2">
              {chips.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => ask(c)}
                  className="rounded-xl border bg-background px-3 py-2 text-left text-sm transition-colors outline-none hover:border-primary/40 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50"
                >
                  {c}
                </button>
              ))}
            </div>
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
            {sending ? <LiveBubble live={live} compact /> : null}
          </ul>
        )}
        <div ref={endRef} />
      </div>

      <Composer
        value={input}
        onChange={setInput}
        onSend={() => ask(input)}
        onStop={stop}
        running={!!live}
        sending={sending}
        inputRef={inputRef}
        placeholder="Hỏi về incident này…"
        className="p-3 md:p-3"
      />
    </section>
  );
}
