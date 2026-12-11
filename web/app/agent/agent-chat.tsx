"use client";

// Trang AI Agent: chat với agent ReAct của backend (POST /api/v1/chat/stream, src/api/routes.py).
// - G5-18: đọc SSE (chat-stream.ts): chữ trạng thái theo chặng, tool call hiện ngay khi chạy xong, nút Dừng (AbortController).
//   Tin đang chạy nằm ở state `live`, KHÔNG nằm trong `messages` nên không bị lưu vào lịch sử; xong mới thêm tin cuối.
//   Backend cũ (404) tự lùi về POST /chat.
// - session_id giữ trong state, gửi lại mỗi lượt; backend lưu lịch sử và ngữ cảnh bền vững.
// - Chat CHỈ ĐỌC (G5-06): không có nút duyệt; thay đổi hệ thống chỉ qua đề xuất trên trang incident.
// - Câu trả lời render Markdown chế độ `untrusted` (không HTML thô, ảnh, link ngoài); tool đã gọi thu gọn mặc định.
// - NEXT_PUBLIC_USE_MOCKS=1: không gọi backend, giả lập stream có độ trễ (mockChatStream; "/429", "/error" để thử lỗi).
// - Lịch sử (cột trái / Sheet trên màn hẹp): danh sách và nội dung lấy từ API chat/sessions.
import { HistoryIcon, PlusIcon } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { AskBar } from "@/components/ask-bar";
import { Robot3D } from "@/components/chat-robot/robot-3d";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { USE_MOCKS } from "@/lib/auth";

import { SUGGESTIONS } from "./chat";
import { deleteConversation as deleteSession, loadConversation, loadConversations, removeLegacyChatStorage, type Conversation } from "./chat-history";
import { Bubble, LiveBubble } from "./chat-ui";
import { FlyingPrompt, flyStartFrom, type FlyStart } from "./fly-prompt";
import { HistoryPanel } from "./history-panel";
import { fromStored, newSessionId, useChatSession } from "./use-chat-session";

export function AgentChat() {
  const [input, setInput] = useState("");
  const [saved, setSaved] = useState<Conversation[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const { messages, setMessages, live, sending, send: sendMessage, stop, sessionId, setSessionId } = useChatSession({
    onSettled: () => {
      inputRef.current?.focus();
      void loadConversations().then(setSaved).catch(() => setHistoryError("Không tải được lịch sử chat. Hãy thử lại trang."));
    },
  });

  // Lịch sử và nội dung đều lấy từ API; dọn kho local cũ một lần khi mở trang.
  const [historyOpen, setHistoryOpen] = useState(false); // Sheet trên màn hẹp

  useEffect(() => {
    removeLegacyChatStorage();
    void loadConversations().then(setSaved).catch(() => setHistoryError("Không tải được lịch sử chat. Hãy thử tải lại trang."));
  }, []);
  const conversations = saved;
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending, live]);

  const send = (text: string) => {
    if (!text.trim() || sending) return;
    setInput("");
    void sendMessage(text);
  };

  // Prompt mẫu bay lên vị trí tin người dùng (fly-prompt.tsx).
  const listRef = useRef<HTMLDivElement>(null);
  const [fly, setFly] = useState<FlyStart | null>(null);
  const endFly = useCallback(() => setFly(null), []);
  const sendSuggestion = (text: string, el: HTMLElement) => {
    if (sending) return;
    setFly(flyStartFrom(el, text));
    send(text);
  };

  const reset = () => {
    setMessages([]);
    setSessionId(newSessionId());
    setInput("");
    setHistoryOpen(false);
    inputRef.current?.focus();
  };

  const openConversation = async (c: Conversation) => {
    setHistoryOpen(false);
    if (sending || c.id === sessionId) return;
    try {
      const detail = await loadConversation(c.id);
      setMessages(detail.messages.map((m, i) => fromStored(m, i + 1)));
      setSessionId(c.id);
      setInput("");
    } catch (error) {
      const missing = (error as { status?: number }).status === 404;
      setSaved((current) => current.filter((item) => item.id !== c.id));
      setHistoryError(missing ? "Cuộc trò chuyện này đã bị xoá hoặc không còn thuộc tài khoản của bạn." : "Không tải được cuộc trò chuyện. Hãy thử lại.");
    }
  };

  const deleteConversation = async (id: string) => {
    try { await deleteSession(id); setSaved((current) => current.filter((c) => c.id !== id)); }
    catch { setHistoryError("Không xoá được cuộc trò chuyện. Hãy thử lại."); return; }
    if (id === sessionId) {
      setMessages([]);
      setSessionId(newSessionId());
    }
  };

  const clearHistory = async () => {
    try {
      await Promise.all(saved.map((c) => deleteSession(c.id)));
      setSaved([]);
    } catch { setHistoryError("Không xoá được toàn bộ lịch sử. Hãy thử lại."); return; }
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
      notice="Lịch sử được lưu trên hệ thống, riêng cho tài khoản của bạn. Agent đọc lại 6 lượt hỏi đáp gần nhất của cuộc trò chuyện."
      error={historyError}
      className={className}
    />
  );

  // Lề dưới nhỏ hơn lề trên (G5-36): cột Lịch sử và khung chat kéo gần xuống đáy màn hình.
  return (
    <main className="flex h-[calc(100svh-var(--app-header-height))] flex-col gap-4 p-4 pb-3 md:p-6 md:pb-4 lg:p-8 lg:pb-4">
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

        {/* Khung chat không bọc card (G5-36): tin và ô hỏi nằm thẳng trên nền trang, rộng tới max-w-5xl. */}
        <div className="flex min-h-0 flex-1 flex-col">
          <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto px-1 py-5 md:px-2" aria-live="polite">
            {messages.length === 0 ? (
              <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center gap-5 text-center">
                {/* Robot 3D (cùng robot trợ lý nổi): nghiêng theo con trỏ, chớp mắt. */}
                <span className="flex h-32 w-36" aria-hidden>
                  <Robot3D distance={5.4} />
                </span>
                <div>
                  <h2 className="text-lg font-semibold">Bạn cần agent hỗ trợ gì?</h2>
                  <p className="mt-(--title-gap) text-sm text-muted-foreground">
                    Agent tra cứu incident, alert, metrics, log và tài liệu vận hành. Agent chỉ đọc: muốn khắc phục thì tạo đề
                    xuất trên trang incident.
                  </p>
                </div>
                <div className="grid w-full gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={(e) => sendSuggestion(s, e.currentTarget)}
                      className="rounded-xl border bg-card px-3.5 py-2.5 text-left text-sm transition-colors outline-none hover:border-primary/40 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <ul className="mx-auto flex max-w-5xl flex-col gap-5">
                {messages.map((m) => (
                  <Bubble key={m.id} m={m} />
                ))}
                {sending ? <LiveBubble live={live} /> : null}
              </ul>
            )}
            <div ref={endRef} />
          </div>
          {fly ? <FlyingPrompt start={fly} containerRef={listRef} onDone={endFly} /> : null}

          {/* Cùng ô hỏi với trang incident (`AskBar`, G5-36). */}
          {/* Đáy ô hỏi cách đáy màn hình bằng lề trang incident (16 / 24 / 32 px), như ô hỏi chế độ NicoSight. */}
          <div className="pt-3 pb-1 md:pb-2 lg:pb-4">
            <AskBar
              id="agent-ask"
              value={input}
              onChange={setInput}
              onSubmit={send}
              label="Hỏi NicoSight"
              placeholder="Hỏi NicoSight về sự cố, dịch vụ, quy trình xử lý…"
              running={!!live}
              busy={sending}
              onStop={stop}
              inputRef={inputRef}
              autoFocus
              className="mx-auto max-w-5xl"
            />
          </div>
        </div>
      </div>
    </main>
  );
}
