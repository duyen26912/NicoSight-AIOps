"use client";

// Nút sao chép mã incident, dùng chung cho trang chi tiết và bảng Phê duyệt.
import { CheckIcon, CopyIcon, XIcon } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

/**
 * Copy ID; trình duyệt không cho dùng clipboard (HTTP qua IP, không phải secure context) → báo rõ, không im lặng.
 * `what` / `icon` (G6-17): dùng lại cho lệnh kubectl ở danh sách bằng chứng.
 */
export function CopyIdButton({
  value,
  what = "mã incident",
  icon: Icon = CopyIcon,
}: {
  value: string;
  what?: string;
  icon?: typeof CopyIcon;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const done = (s: "copied" | "failed") => {
    setState(s);
    setTimeout(() => setState("idle"), 2000);
  };
  const copy = () => {
    if (!navigator.clipboard) return done("failed");
    navigator.clipboard.writeText(value).then(
      () => done("copied"),
      () => done("failed"),
    );
  };
  const label = state === "copied" ? "Đã sao chép" : state === "failed" ? "Không sao chép được" : "Sao chép";
  return (
    <span className="flex items-center gap-1" aria-live="polite">
      <Button
        variant="ghost"
        size="icon-xs"
        onClick={copy}
        aria-label={`${label} ${what}`}
        title={state === "idle" ? `Sao chép ${what}` : label}
        className="shrink-0 text-muted-foreground"
      >
        {state === "copied" ? (
          <CheckIcon className="text-success" aria-hidden />
        ) : state === "failed" ? (
          <XIcon className="text-critical" aria-hidden />
        ) : (
          <Icon aria-hidden />
        )}
      </Button>
      {state === "failed" ? <span className="text-xs text-critical">Không sao chép được</span> : null}
    </span>
  );
}
