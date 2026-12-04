"use client";

// Ô hỏi NicoSight (G5-33, G5-36): MỘT component cho mọi ô nhập prompt gửi agent: ô dính đáy trang incident (chế độ
// NicoSight, `QuickAsk`), ô nhập của khung chat bên phải trang incident và trang Trợ lý AI (`/agent`), để các ô giống hệt
// nhau. Trang incident: mở khung chat thì ô ngoài hạ xuống, ô trong khung bắn lên (`askMotion`). Ô nhập một dòng, Enter
// gửi. Nút "Khung chat" chỉ có khi truyền `onToggleChat`; chip chỉ có khi truyền `chips`.
import { MessagesSquareIcon, SendIcon, SparklesIcon, SquareIcon } from "lucide-react";
import type { Ref } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const LABEL = "Hỏi NicoSight về incident này";
const PLACEHOLDER = "Hỏi NicoSight về những gì đang diễn ra…";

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
  /** Agent đang trả lời: nút "Hỏi" thành "Dừng" (chỉ khi có `onStop`). */
  running?: boolean;
  /** Đang gửi: khoá nút "Hỏi". */
  busy?: boolean;
  onStop?: () => void;
  /** Nút "Khung chat" (chỉ trang incident): ngoài trang thì mở, trong khung thì đóng. */
  chatOpen?: boolean;
  onToggleChat?: () => void;
  inputRef?: Ref<HTMLInputElement>;
  className?: string;
}) {
  const submit = (text: string) => {
    if (text.trim()) onSubmit(text.trim());
  };
  return (
    <section aria-label={label} className={cn("rounded-2xl border bg-card p-3 shadow-lg", className)}>
      <form
        className="flex items-center gap-2"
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
        <input
          id={id}
          ref={inputRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          autoComplete="off"
          autoFocus={autoFocus}
          maxLength={5000}
          className="h-9 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
        />
        {running && onStop ? (
          <Button type="button" variant="outline" size="sm" onClick={onStop}>
            <SquareIcon aria-hidden />
            Dừng
          </Button>
        ) : (
          <Button type="submit" size="sm" disabled={busy || !value.trim()}>
            <SendIcon aria-hidden />
            Hỏi
          </Button>
        )}
        {onToggleChat ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onToggleChat}
            aria-expanded={chatOpen}
            title={chatOpen ? "Đóng khung chat" : "Mở khung chat (lịch sử hỏi đáp)"}
          >
            <MessagesSquareIcon aria-hidden />
            <span className="hidden sm:inline">Khung chat</span>
          </Button>
        ) : null}
      </form>
      {chips.length ? (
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
