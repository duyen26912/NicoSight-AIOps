"use client";

// Khung lệnh kiểu terminal (G5-33): nền đen, dấu "$" đầu dòng, font code (JetBrains Mono, khai báo ở app/layout.tsx →
// class `font-code`), nút sao chép ở cuối. Trình duyệt không cho dùng clipboard (HTTP qua IP, không phải secure
// context) → báo rõ, không im lặng (giống nút sao chép mã incident).
// `shell={false}` (G5-36): cùng khung cho nội dung không phải lệnh shell (truy vấn PromQL…), bỏ dấu "$".
// `language="yaml"`: tô màu YAML (manifest); `fullHeight`: không giới hạn chiều cao (hiện đủ manifest).
import { CheckIcon, CopyIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";

import { highlightYaml } from "./yaml-highlight";

export function CommandBox({
  command,
  shell = true,
  language,
  fullHeight = false,
  className,
}: {
  command: string;
  /** Tô màu cú pháp; hiện chỉ có YAML. */
  language?: "yaml";
  /** Hiện đủ nội dung, không giới hạn chiều cao / không cuộn bên trong. */
  fullHeight?: boolean;
  /** Lệnh shell: có dấu "$" đầu dòng. false: truy vấn / đoạn code khác, không có "$". */
  shell?: boolean;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const done = (s: "copied" | "failed") => {
    setState(s);
    setTimeout(() => setState("idle"), 2000);
  };
  const copy = () => {
    if (!navigator.clipboard) return done("failed");
    navigator.clipboard.writeText(command).then(
      () => done("copied"),
      () => done("failed"),
    );
  };
  const label = state === "copied" ? "Đã sao chép" : state === "failed" ? "Không sao chép được" : shell ? "Sao chép lệnh" : "Sao chép";
  return (
    <div
      className={cn(
        "flex items-start gap-2 rounded-lg border border-zinc-800 bg-zinc-950 py-2 pr-2 pl-3 text-zinc-100 dark:bg-black",
        className,
      )}
    >
      <code
        className={cn(
          "min-w-0 flex-1 py-0.5 font-code text-[13px] leading-relaxed break-all whitespace-pre-wrap",
          !fullHeight && "max-h-40 overflow-y-auto",
        )}
      >
        {shell ? (
          <span className="text-zinc-500 select-none" aria-hidden>
            ${" "}
          </span>
        ) : null}
        {language === "yaml" ? highlightYaml(command) : command}
      </code>
      <span className="flex shrink-0 items-center gap-1.5" aria-live="polite">
        {state === "failed" ? <span className="text-xs text-red-400">Không sao chép được</span> : null}
        <button
          type="button"
          onClick={copy}
          aria-label={label}
          title={label}
          className="flex size-7 cursor-pointer items-center justify-center rounded-md text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-zinc-100 focus-visible:ring-2 focus-visible:ring-zinc-500 focus-visible:outline-none [&_svg]:size-4"
        >
          {state === "copied" ? (
            <CheckIcon className="text-emerald-400" aria-hidden />
          ) : state === "failed" ? (
            <XIcon className="text-red-400" aria-hidden />
          ) : (
            <CopyIcon aria-hidden />
          )}
        </button>
      </span>
    </div>
  );
}
