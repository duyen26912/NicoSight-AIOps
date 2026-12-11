"use client";

// Cửa sổ chat của robot trợ lý nổi: modal giữa màn hình, nền phía sau làm mờ. Dùng ĐÚNG luồng chat của trang Trợ lý AI
// (useChatSession: POST /api/v1/chat/stream, xử lý lỗi / 429 / guardrail; Bubble / LiveBubble render Markdown untrusted;
// AskBar; HistoryPanel đọc lịch sử từ API). Không gửi `context` nên lịch sử chung với trang /agent.
// Chỉ tải (next/dynamic) khi bấm robot lần đầu; sau đó giữ mount để thu nhỏ không mất cuộc trò chuyện.
// - Thu nhỏ (hoặc Esc / bấm nền mờ): ẩn cửa sổ, agent vẫn trả lời tiếp, robot ở góc báo trạng thái.
// - Đóng: dừng câu đang chạy, lần mở sau là cuộc trò chuyện mới (cuộc cũ vẫn ở Lịch sử).
import { HistoryIcon, MinusIcon, SquarePenIcon, XIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { AskBar } from "@/components/ask-bar";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { SUGGESTIONS } from "@/app/agent/chat";
import { deleteConversation as deleteSession, loadConversation, loadConversations, type Conversation } from "@/app/agent/chat-history";
import { Bubble, LiveBubble } from "@/app/agent/chat-ui";
import { HistoryPanel } from "@/app/agent/history-panel";
import { fromStored, newSessionId, useChatSession } from "@/app/agent/use-chat-session";

import { RobotFace, type RobotState } from "./robot-face";
import { Robot3D } from "./robot-3d";

/** Thời gian mắt robot "nói" sau khi câu trả lời về (backend trả cả câu một lần, không stream từng chữ). */
const SPEAK_MS = 1800;

export default function RobotChatWindow({
  open,
  onMinimize,
  onClose,
  onStateChange,
}: {
  open: boolean;
  onMinimize: () => void;
  onClose: () => void;
  onStateChange: (s: RobotState) => void;
}) {
  const [input, setInput] = useState("");
  const [saved, setSaved] = useState<Conversation[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const refreshHistory = () =>
    void loadConversations().then(setSaved).catch(() => setHistoryError("Không tải được lịch sử chat. Hãy thử lại."));
  const { messages, setMessages, live, sending, send, stop, sessionId, setSessionId } = useChatSession({
    onSettled: () => {
      inputRef.current?.focus({ preventScroll: true });
      refreshHistory();
    },
  });

  // Mở lần đầu: khung hình sau mới bật lớp "hiện" để chuyển động phóng ra vẫn chạy.
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!open) {
      const t = setTimeout(() => setShown(false), 0);
      return () => clearTimeout(t);
    }
    const f = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(f);
  }, [open]);

  // Mở: khoá cuộn trang phía sau, focus ô nhập, Esc để thu nhỏ.
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const t = setTimeout(() => inputRef.current?.focus({ preventScroll: true }), 50);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) onMinimize();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      clearTimeout(t);
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onMinimize]);

  // Lịch sử: chỉ tải khi mở cửa sổ (đóng thì không gọi gì).
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(refreshHistory, 0);
    return () => clearTimeout(t);
  }, [open]);

  // Câu trả lời mới của agent: mắt robot "nói" một lúc.
  const agentCount = messages.filter((m) => m.role === "agent").length;
  const lastAgentCount = useRef(0);
  useEffect(() => {
    if (agentCount <= lastAgentCount.current) {
      lastAgentCount.current = agentCount;
      return;
    }
    lastAgentCount.current = agentCount;
    const on = setTimeout(() => setSpeaking(true), 0);
    const off = setTimeout(() => setSpeaking(false), SPEAK_MS);
    return () => {
      clearTimeout(on);
      clearTimeout(off);
    };
  }, [agentCount]);

  const state: RobotState = sending ? "thinking" : speaking ? "speaking" : "idle";
  useEffect(() => onStateChange(state), [state, onStateChange]);

  useEffect(() => {
    const list = listRef.current;
    if (open && !showHistory && list) list.scrollTo({ top: list.scrollHeight, behavior: "smooth" });
  }, [messages, live, sending, open, showHistory]);

  const ask = (text: string) => {
    if (!text.trim() || sending) return;
    setInput("");
    void send(text);
  };

  const focusInput = () => setTimeout(() => inputRef.current?.focus(), 0);

  const reset = () => {
    setMessages([]);
    setSessionId(newSessionId());
    setInput("");
    setShowHistory(false);
    focusInput();
  };

  // Đóng khi agent đang trả lời: dừng trước, chờ hook ghi xong tin "Đã dừng" rồi mới dọn, để tin đó không rơi vào cuộc mới.
  const resetWhenIdle = useRef(false);
  useEffect(() => {
    if (sending || !resetWhenIdle.current) return;
    resetWhenIdle.current = false;
    const t = setTimeout(reset, 0);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy khi hết đang gửi
  }, [sending]);

  const close = () => {
    if (sending) {
      resetWhenIdle.current = true;
      stop();
    } else reset();
    onClose();
  };

  const openConversation = async (c: Conversation) => {
    setShowHistory(false);
    if (sending || c.id === sessionId) return;
    try {
      const detail = await loadConversation(c.id);
      setMessages(detail.messages.map((m, i) => fromStored(m, i + 1)));
      setSessionId(c.id);
      setInput("");
      focusInput();
    } catch (error) {
      setSaved((current) => current.filter((item) => item.id !== c.id));
      setHistoryError((error as { status?: number }).status === 404 ? "Cuộc trò chuyện đã bị xoá hoặc không còn thuộc tài khoản của bạn." : "Không tải được cuộc trò chuyện. Hãy thử lại.");
    }
  };

  const deleteConversation = async (id: string) => {
    try {
      await deleteSession(id);
      setSaved((current) => current.filter((c) => c.id !== id));
    } catch {
      setHistoryError("Không xoá được cuộc trò chuyện. Hãy thử lại.");
      return;
    }
    if (id === sessionId) {
      setMessages([]);
      setSessionId(newSessionId());
    }
  };

  const clearHistory = async () => {
    try {
      await Promise.all(saved.map((c) => deleteSession(c.id)));
    } catch {
      setHistoryError("Không xoá được toàn bộ lịch sử. Hãy thử lại.");
      return;
    }
    setSaved([]);
    setMessages([]);
    setSessionId(newSessionId());
  };

  const visible = open && shown;
  const status = sending ? "Đang xử lý" : speaking ? "Đang trả lời" : "Sẵn sàng";

  return (
    <div className={cn("fixed inset-0 z-50", !open && "pointer-events-none")} inert={!open} aria-hidden={!open}>
      {/* Nền mờ: bấm vào để thu nhỏ. */}
      <div
        className={cn("absolute inset-0 bg-black/30 backdrop-blur-sm transition-opacity duration-200", visible ? "opacity-100" : "opacity-0")}
        onClick={onMinimize}
        aria-hidden
      />
      <section
        role="dialog"
        aria-modal="true"
        aria-label="Trợ lý AI"
        className={cn(
          "absolute inset-2 flex origin-bottom-right flex-col overflow-hidden rounded-2xl border bg-card text-card-foreground shadow-2xl transition-[opacity,scale,translate] duration-200 ease-out",
          "sm:inset-auto sm:top-1/2 sm:left-1/2 sm:h-[min(52rem,calc(100dvh-4rem))] sm:w-[min(72rem,calc(100vw-4rem))] sm:-translate-x-1/2 sm:-translate-y-1/2",
          visible ? "scale-100 opacity-100" : "scale-95 opacity-0",
        )}
      >
        <header className="flex shrink-0 items-center gap-3 border-b px-4 py-3 sm:px-5">
          <span className="flex h-10 w-12 shrink-0 drop-shadow-[0_3px_6px_rgb(0_0_0/0.25)]">
            <RobotFace state={state} />
          </span>
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-0.5">
            <h2 className="truncate text-base font-semibold text-foreground">Trợ lý AI</h2>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
              <span className={cn("size-1.5 rounded-full", sending ? "animate-pulse bg-warning" : "bg-success")} aria-hidden />
              {status}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <Button variant="ghost" size="icon-sm" onClick={reset} disabled={sending || !messages.length} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">
              <SquarePenIcon aria-hidden />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => setShowHistory((v) => !v)}
              aria-pressed={showHistory}
              aria-label="Lịch sử trò chuyện"
              title="Lịch sử trò chuyện"
              className="aria-pressed:bg-primary/10 aria-pressed:text-primary"
            >
              <HistoryIcon aria-hidden />
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={onMinimize} aria-label="Thu nhỏ trợ lý AI" title="Thu nhỏ">
              <MinusIcon aria-hidden />
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={close} aria-label="Đóng trợ lý AI" title="Đóng">
              <XIcon aria-hidden />
            </Button>
          </div>
        </header>

        {showHistory ? (
          <HistoryPanel
            conversations={saved}
            activeId={sessionId}
            disabled={sending}
            onOpen={openConversation}
            onNew={reset}
            onDelete={deleteConversation}
            onClear={clearHistory}
            error={historyError}
            className="min-h-0 flex-1"
          />
        ) : null}

        <div ref={listRef} className={cn("min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6", showHistory && "hidden")} aria-live="polite">
          {messages.length === 0 && !sending ? (
            <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center gap-3 text-center">
              <span className="flex h-32 w-36">
                <Robot3D state={state} paused={!open} distance={5.4} />
              </span>
              <h3 className="text-lg font-semibold text-foreground">Tôi có thể giúp gì cho bạn?</h3>
              <p className="max-w-md text-sm text-muted-foreground">
                Hỏi về incident, log, metric hay sự kiện K8s. Agent chỉ đọc; khắc phục đi qua đề xuất và Team Lead duyệt.
              </p>
            </div>
          ) : (
            <ul className="mx-auto flex max-w-4xl flex-col gap-4">
              {messages.map((m) => (
                <Bubble key={m.id} m={m} />
              ))}
              {sending ? <LiveBubble live={live} /> : null}
            </ul>
          )}
        </div>

        <div className={cn("shrink-0 border-t bg-card p-3 sm:px-5 sm:pb-4", showHistory && "hidden")}>
          <AskBar
            id="robot-chat-ask"
            value={input}
            onChange={setInput}
            onSubmit={ask}
            chips={messages.length === 0 ? SUGGESTIONS : []}
            label="Hỏi Trợ lý AI"
            placeholder="Hỏi NicoSight bất cứ điều gì…"
            running={!!live}
            busy={sending}
            onStop={stop}
            inputRef={inputRef}
            className="mx-auto max-w-4xl shadow-none"
          />
        </div>
      </section>
    </div>
  );
}
