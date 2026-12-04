"use client";

// Thành phần giao diện chat dùng chung (G5-22): trang Trợ lý AI và cột chat của trang incident.
// Câu trả lời render Markdown chế độ `untrusted` (không HTML thô, ảnh, link ngoài); tool đã gọi thu gọn mặc định.
import { BotIcon, LoaderCircleIcon, SendHorizontalIcon, SquareIcon, UserIcon, type LucideIcon } from "lucide-react";
import Image from "next/image";
import type { FormEvent, KeyboardEvent, ReactNode, Ref } from "react";

import { formatClock } from "@/components/incident-display";
import { MarkdownLite } from "@/components/markdown-lite";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

import { AnswerMeta, PartialNotice, ToolCallList } from "./chat-details";
import { stageLabel, type StreamState } from "./chat-stream";
import type { ChatMessage } from "./use-chat-session";

/** Icon agent (robot đeo tai nghe, nền trong suốt): avatar bên trái tin của agent; bản lớn ở màn hình chưa chat. */
export const AGENT_ICON = "/brand/agent-robot-glow.png";

export function AgentAvatar({ className }: { className?: string }) {
  return (
    <span className={cn("relative flex size-8 shrink-0", className)} aria-hidden>
      <Image src={AGENT_ICON} alt="" fill sizes="32px" className="object-contain" />
    </span>
  );
}

/**
 * Một tin nhắn. `plain`: câu trả lời của agent không có khung nền, chữ nằm thẳng trên nền khung chat (khung chat
 * theo incident, G5-33); trang Trợ lý AI giữ bong bóng.
 */
export function Bubble({ m, footer, compact, plain }: { m: ChatMessage; footer?: ReactNode; compact?: boolean; plain?: boolean }) {
  const mine = m.role === "user";
  const agent = m.role === "agent";
  return (
    <li className={cn("flex gap-3", compact && "gap-2", mine && "flex-row-reverse")}>
      {agent ? (
        <AgentAvatar className={cn(compact && "size-7")} />
      ) : (
        <span
          className={cn(
            "flex size-8 shrink-0 items-center justify-center rounded-full",
            compact && "size-7",
            mine ? "bg-primary text-primary-foreground" : "bg-destructive/10 text-destructive",
          )}
          aria-hidden
        >
          {mine ? <UserIcon className="size-4" /> : <BotIcon className="size-4" />}
        </span>
      )}
      <div className={cn("flex min-w-0 flex-col gap-1", compact ? "max-w-[88%]" : "max-w-[80%]", mine && "items-end", plain && agent && "max-w-none flex-1")}>
        {/* plain (khung chat theo incident, G5-36): tool đã gọi giữ chỗ phía trên câu trả lời như lúc đang chạy. */}
        {plain && m.toolCalls?.length ? <ToolCallList calls={m.toolCalls} className="mt-1" /> : null}
        <div
          className={cn(
            "max-w-full rounded-2xl px-4 py-2.5 text-sm leading-relaxed break-words",
            compact && "px-3 py-2",
            mine && "rounded-tr-sm bg-primary whitespace-pre-wrap text-primary-foreground",
            agent && (plain ? "px-0 pt-1 text-foreground" : "rounded-tl-sm bg-muted text-foreground"),
            m.role === "error" && "rounded-tl-sm border border-destructive/30 bg-destructive/5 whitespace-pre-wrap text-destructive",
          )}
        >
          {agent ? <MarkdownLite source={m.text} untrusted /> : m.text}
        </div>
        {m.partial ? <PartialNotice /> : null}
        {footer}
        <AnswerMeta time={formatClock(m.at)} toolCalls={plain ? undefined : m.toolCalls} costUsd={m.costUsd} />
      </div>
    </li>
  );
}

/** Tin agent đang chạy: chữ trạng thái theo chặng + tool đã chạy xong. */
export function LiveBubble({ live, compact, plain }: { live: StreamState | null; compact?: boolean; plain?: boolean }) {
  return (
    <li className={cn("flex gap-3 text-sm text-muted-foreground", compact && "gap-2")}>
      <AgentAvatar className={cn(compact && "size-7")} />
      {/* plain: cùng bề rộng với câu trả lời xong (Bubble plain) để danh sách tool không nhảy khi agent trả lời xong. */}
      <div className={cn("flex max-w-[80%] min-w-0 flex-col gap-2 pt-1.5", plain && "max-w-none flex-1")}>
        <p className="flex items-center gap-2">
          <LoaderCircleIcon className="size-4 shrink-0 animate-spin" aria-hidden />
          {live ? stageLabel(live) : "Agent đang xử lý…"}
        </p>
        {live?.toolCalls.length ? <ToolCallList calls={live.toolCalls} /> : null}
      </div>
    </li>
  );
}

/** Ô nhập: Enter gửi, Shift+Enter xuống dòng; đang chạy thì nút Dừng thay nút Gửi. */
export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  running,
  sending,
  inputRef,
  placeholder = "Nhập câu hỏi cho agent… (Enter để gửi, Shift+Enter xuống dòng)",
  autoFocus,
  className,
  sendIcon: SendIcon = SendHorizontalIcon,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop: () => void;
  running: boolean;
  sending: boolean;
  inputRef?: Ref<HTMLTextAreaElement>;
  placeholder?: string;
  autoFocus?: boolean;
  className?: string;
  sendIcon?: LucideIcon;
}) {
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSend();
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      onSend();
    }
  };
  return (
    <form onSubmit={onSubmit} className={cn("border-t p-3 md:p-4", className)}>
      <div className="mx-auto flex max-w-3xl items-end gap-2">
        <Textarea
          ref={inputRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          aria-label="Tin nhắn cho agent"
          maxLength={5000}
          rows={1}
          className="max-h-40 min-h-11 resize-none rounded-2xl px-4 py-2.5"
          autoFocus={autoFocus}
        />
        {running ? (
          <Button type="button" size="icon-lg" variant="outline" className="size-11 shrink-0 rounded-full" onClick={onStop} aria-label="Dừng">
            <SquareIcon aria-hidden />
          </Button>
        ) : (
          <Button type="submit" size="icon-lg" className="size-11 shrink-0 rounded-full" disabled={sending || !value.trim()} aria-label="Gửi">
            <SendIcon aria-hidden />
          </Button>
        )}
      </div>
    </form>
  );
}
