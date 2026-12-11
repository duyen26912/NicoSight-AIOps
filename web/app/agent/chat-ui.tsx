"use client";

// Thành phần giao diện chat dùng chung (G5-22): trang Trợ lý AI và cột chat của trang incident.
// Câu trả lời render Markdown chế độ `untrusted` (không HTML thô, ảnh, link ngoài); tool đã gọi thu gọn mặc định.
import { BotIcon, LoaderCircleIcon, UserIcon } from "lucide-react";
import Image from "next/image";
import type { ReactNode } from "react";

import { formatClock } from "@/components/incident-display";
import { MarkdownLite } from "@/components/markdown-lite";
import { cn } from "@/lib/utils";

import { AnswerMeta, PartialNotice, ToolCallList } from "./chat-details";
import { stageLabel, type StreamState } from "./chat-stream";
import type { ChatMessage } from "./use-chat-session";

/** Icon agent (robot vỏ trắng, mặt kính đen, mắt tím; nền trong suốt): avatar bên trái tin của agent, cùng hình với robot
 *  trợ lý nổi (components/chat-robot). Trang Trợ lý AI dùng robot 3D ở màn hình chưa chat. */
export const AGENT_ICON = "/brand/agent-robot-3d.webp";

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
          data-user-bubble={mine ? m.id : undefined}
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
