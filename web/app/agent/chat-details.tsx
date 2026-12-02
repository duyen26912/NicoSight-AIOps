// Phần phụ dưới câu trả lời của agent (G5-08): nhãn trả lời một phần, tool đã gọi (thu gọn mặc định), chi phí.
import { CheckIcon, ChevronDownIcon, CircleAlertIcon, XIcon } from "lucide-react";
import { useState } from "react";

import type { ChatToolCall } from "@/lib/types";
import { cn } from "@/lib/utils";

import { formatCost, formatToolArgs, toolErrorLabel } from "./chat";

export function PartialNotice() {
  return (
    <p className="flex items-start gap-1.5 px-1 text-sm text-amber-700 dark:text-amber-400">
      <CircleAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      Trả lời một phần: agent hết thời gian, hết lượt gọi tool hoặc chạm trần chi phí. Hãy hỏi hẹp hơn.
    </p>
  );
}

/** Danh sách tool đã gọi; dùng cho tin đã xong (thu gọn) và tin đang chạy (mở sẵn, G5-18). */
export function ToolCallList({ calls }: { calls: ChatToolCall[] }) {
  return (
    <ol className="max-w-full space-y-1.5 rounded-lg bg-muted/60 p-2.5 text-xs text-muted-foreground">
      {calls.map((c, i) => (
        <li key={i} className="flex items-start gap-1.5">
          {c.ok ? (
            <CheckIcon className="mt-0.5 size-3.5 shrink-0 text-emerald-600" aria-label="Thành công" />
          ) : (
            <XIcon className="mt-0.5 size-3.5 shrink-0 text-destructive" aria-label="Lỗi" />
          )}
          <div className="min-w-0 break-all">
            <span className="font-mono font-semibold text-foreground">{c.name}</span>{" "}
            <span className="font-mono">{formatToolArgs(c.args)}</span>
            {c.ok ? null : <p className="text-destructive">{toolErrorLabel(c.error)}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function AnswerMeta({ time, toolCalls, costUsd }: { time: string; toolCalls?: ChatToolCall[]; costUsd?: number }) {
  const [open, setOpen] = useState(false);
  const cost = formatCost(costUsd);
  const calls = toolCalls ?? [];
  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-1 text-xs text-muted-foreground">
        <span>{time}</span>
        {calls.length ? (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="inline-flex items-center gap-0.5 rounded hover:text-foreground"
            aria-expanded={open}
          >
            Đã gọi {calls.length} tool <ChevronDownIcon className={cn("size-3.5 transition-transform", open && "rotate-180")} aria-hidden />
          </button>
        ) : null}
        {cost ? <span>Chi phí {cost}</span> : null}
      </div>
      {open && calls.length ? <ToolCallList calls={calls} /> : null}
    </>
  );
}
