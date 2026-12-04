// Phần phụ dưới câu trả lời của agent (G5-08): nhãn trả lời một phần, tool đã gọi (thu gọn mặc định), chi phí.
import { CheckIcon, ChevronDownIcon, CircleAlertIcon, XIcon } from "lucide-react";
import { useState } from "react";

import type { ChatToolCall } from "@/lib/types";
import { cn } from "@/lib/utils";

import { formatCost, formatToolArgs, toolErrorLabel } from "./chat";

export function PartialNotice() {
  return (
    <p className="flex items-start gap-1.5 px-1 text-sm text-warning">
      <CircleAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      Trả lời một phần: agent hết thời gian, hết lượt gọi tool hoặc chạm trần chi phí. Hãy hỏi hẹp hơn.
    </p>
  );
}

/**
 * Danh sách tool đã gọi; dùng cho tin đã xong và tin đang chạy (mở sẵn, G5-18). Mỗi tool bấm được để xem input (args)
 * và output (G5-36), mặc định thu gọn. Output là dữ liệu từ hệ thống (log, alert…): hiện dạng chữ thuần, không render.
 */
export function ToolCallList({ calls, className }: { calls: ChatToolCall[]; className?: string }) {
  return (
    <ol className={cn("max-w-full space-y-0.5 rounded-lg bg-muted/60 p-1.5 text-xs text-muted-foreground", className)}>
      {calls.map((c, i) => (
        <ToolCallItem key={i} c={c} />
      ))}
    </ol>
  );
}

function ToolCallItem({ c }: { c: ChatToolCall }) {
  const [open, setOpen] = useState(false);
  const args = formatToolArgs(c.args);
  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full cursor-pointer items-start gap-1.5 rounded-md px-1 py-1 text-left hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        {c.ok ? (
          <CheckIcon className="mt-0.5 size-3.5 shrink-0 text-success" aria-label="Thành công" />
        ) : (
          <XIcon className="mt-0.5 size-3.5 shrink-0 text-destructive" aria-label="Lỗi" />
        )}
        <span className="min-w-0 flex-1">
          {/* Một dòng kiểu lời gọi hàm: name(a=1, b=2); thu gọn thì cắt "…" ở cuối, mở ra thì xuống dòng đủ. */}
          <span className={cn("block font-mono", open ? "break-all" : "truncate")} title={open ? undefined : `${c.name}(${args})`}>
            <span className="font-semibold text-foreground">{c.name}</span>({args})
          </span>
          {c.ok ? null : <span className="block text-destructive">{toolErrorLabel(c.error)}</span>}
        </span>
        <ChevronDownIcon className={cn("mt-0.5 size-3.5 shrink-0 transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {open ? (
        <div className="mt-1 mb-1.5 ml-6 space-y-2 pr-1">
          <ToolIO label="Input" value={c.args && Object.keys(c.args).length ? JSON.stringify(c.args, null, 2) : "(không có tham số)"} />
          <ToolIO label="Output" value={c.output || "(không có output: câu trả lời cũ, lưu trước khi có tính năng này)"} />
        </div>
      ) : null}
    </li>
  );
}

function ToolIO({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="mb-0.5 font-semibold text-foreground">{label}</p>
      <pre className="max-h-60 overflow-auto rounded-md border bg-card px-2.5 py-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap break-all text-foreground">
        {value}
      </pre>
    </div>
  );
}

export function AnswerMeta({ time, toolCalls, costUsd }: { time: string; toolCalls?: ChatToolCall[]; costUsd?: number }) {
  // toolCalls bỏ trống: không có nút "Đã gọi N tool" (khung chat theo incident hiện danh sách tool phía trên câu trả lời).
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
