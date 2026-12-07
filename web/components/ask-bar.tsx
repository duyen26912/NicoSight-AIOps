"use client";

// Ô hỏi NicoSight (G5-33, G5-36): MỘT component cho mọi ô nhập prompt gửi agent: ô dính đáy trang incident (chế độ
// NicoSight, `QuickAsk`), ô nhập của khung chat bên phải trang incident và trang Trợ lý AI (`/agent`), để các ô giống hệt
// nhau. Trang incident: mở khung chat thì ô ngoài hạ xuống, ô trong khung bắn lên (`askMotion`). Enter để gửi,
// Shift+Enter để xuống dòng. Nút "Khung chat" chỉ có khi truyền `onToggleChat`; chip hiện khi ô hỏi trống.
import { ArrowUpIcon, MessagesSquareIcon, SparklesIcon, SquareIcon } from "lucide-react";
import type { Ref } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const LABEL = "Hỏi NicoSight về incident này";
const PLACEHOLDER = "Hỏi NicoSight về những gì đang diễn ra…";
const INPUT_LAYOUT =
  "col-start-1 row-start-1 w-full min-w-0 min-h-9 max-h-[min(10rem,30dvh)] py-2 text-sm";

/** Chuyển động hiện / ẩn: ẩn thì hạ xuống và mờ đi ngay, hiện thì chờ ô kia đi khuất rồi bật lên (hơi nảy). */
const MOTION = "transition-[translate,opacity] motion-reduce:transition-none";
export const askMotion = (shown: boolean, distance: string) =>
  cn(
    MOTION,
    shown
      ? "translate-y-0 opacity-100 delay-150 duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)]"
      : cn(distance, "pointer-events-none opacity-0 duration-150 ease-in"),
  );

export function AskBar({
  id,
  value,
  onChange,
  onSubmit,
  chips = [],
  label = LABEL,
  placeholder = PLACEHOLDER,
  autoFocus,
  running = false,
  busy = false,
  onStop,
  chatOpen,
  onToggleChat,
  inputRef,
  chatButtonRef,
  className,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  onSubmit: (text: string) => void;
  chips?: string[];
  label?: string;
  placeholder?: string;
  autoFocus?: boolean;
  /** Agent đang trả lời: nút gửi thành nút dừng (chỉ khi có `onStop`). */
  running?: boolean;
  /** Đang gửi: khoá nút gửi. */
  busy?: boolean;
  onStop?: () => void;
  /** Nút "Khung chat" (chỉ trang incident): ngoài trang thì mở, trong khung thì đóng. */
  chatOpen?: boolean;
  onToggleChat?: () => void;
  inputRef?: Ref<HTMLTextAreaElement>;
  chatButtonRef?: Ref<HTMLButtonElement>;
  className?: string;
}) {
  const hasInput = value !== "";
  const submit = (text: string) => {
    if (!busy && !running && text.trim()) onSubmit(text.trim());
  };
  return (
    <section aria-label={label} className={cn("@container rounded-2xl border bg-card p-3 shadow-lg", className)}>
      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit(value);
        }}
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary" aria-hidden>
          <SparklesIcon className="size-4.5" />
        </span>
        <label htmlFor={id} className="sr-only">
          {label}
        </label>
        <div className="grid min-w-0 flex-1">
          {/* Giữ gợi ý trên một dòng, rồi dùng cùng ô lưới để đo nội dung đã xuống dòng. */}
          <div
            aria-hidden
            className={cn(
              INPUT_LAYOUT,
              hasInput ? "invisible overflow-hidden whitespace-pre-wrap wrap-anywhere" : "pointer-events-none truncate text-muted-foreground",
            )}
          >
            {hasInput ? `${value} ` : placeholder}
          </div>
          <textarea
            id={id}
            ref={inputRef}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
              e.preventDefault();
              submit(value);
            }}
            autoComplete="off"
            autoFocus={autoFocus}
            maxLength={5000}
            className={cn(INPUT_LAYOUT, "resize-none overflow-x-hidden bg-transparent whitespace-pre-wrap wrap-anywhere outline-none")}
          />
        </div>
        {/* Nút phụ trước, nút gửi luôn ở cuối ô (07/12). "Khung chat" chỉ có ở ô hỏi nhanh ngoài trang. */}
        {onToggleChat ? (
          <Button
            ref={chatButtonRef}
            type="button"
            variant="ghost"
            size="sm"
            className="h-9 text-muted-foreground hover:text-foreground"
            onClick={onToggleChat}
            aria-expanded={chatOpen}
            title={chatOpen ? "Đóng khung chat" : "Mở khung chat (lịch sử hỏi đáp)"}
          >
            <MessagesSquareIcon aria-hidden />
            <span className="hidden @sm:inline">Khung chat</span>
          </Button>
        ) : null}
        {running && onStop ? (
          <Button
            type="button"
            size="icon-lg"
            variant="outline"
            className="shrink-0 rounded-full"
            onClick={onStop}
            aria-label="Dừng trả lời"
            title="Dừng trả lời"
          >
            <SquareIcon className="size-3.5 fill-current" aria-hidden />
          </Button>
        ) : (
          // Nút gửi tròn, chỉ icon: ô trống thì xám (không phải màu chủ đạo nhạt trông như lỗi), có chữ thì màu chủ đạo.
          <Button
            type="submit"
            size="icon-lg"
            className={cn(
              "shrink-0 rounded-full transition-colors disabled:opacity-100",
              value.trim() && !busy ? "" : "bg-muted text-muted-foreground",
            )}
            disabled={busy || !value.trim()}
            aria-label="Gửi câu hỏi (Enter)"
            title="Gửi (Enter) · xuống dòng: Shift+Enter"
          >
            <ArrowUpIcon className="size-4.5" aria-hidden />
          </Button>
        )}
      </form>
      {!hasInput && chips.length ? (
        <div className="mt-2 flex flex-wrap gap-1.5 pl-11">
          {chips.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => submit(c)}
              disabled={busy}
              className="cursor-pointer rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:bg-primary/5 hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
            >
              {c}
            </button>
          ))}
        </div>
      ) : null}
    </section>
  );
}
