"use client";

// Cột "Lịch sử" của trang AI Agent: tìm theo tiêu đề / nội dung, nhóm theo ngày, mở lại / xoá từng cuộc, xoá toàn bộ.
// Desktop (≥ lg): cột trái cố định. Màn hẹp: cùng nội dung trong Sheet (mở bằng nút "Lịch sử" ở đầu trang).
import { HistoryIcon, MessageSquareTextIcon, PlusIcon, SearchIcon, Trash2Icon } from "lucide-react";
import { useMemo, useState } from "react";

import { useNow } from "@/app/incidents/[id]/hooks";
import { relativeTime } from "@/components/incident-display";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

import { groupByDate, turnCountLabel, type Conversation } from "./chat-history";

export function HistoryPanel({
  conversations,
  activeId,
  disabled,
  onOpen,
  onNew,
  onDelete,
  onClear,
  notice = "Lịch sử được lưu trên hệ thống, riêng cho tài khoản của bạn. Agent đọc lại 6 lượt hỏi đáp gần nhất của cuộc trò chuyện.",
  error,
  className,
}: {
  conversations: Conversation[];
  activeId: string;
  /** Agent đang trả lời: khoá chuyển cuộc để câu trả lời không rơi vào cuộc khác. */
  disabled: boolean;
  onOpen: (c: Conversation) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onClear: () => void;
  notice?: string;
  error?: string | null;
  className?: string;
}) {
  const [query, setQuery] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);
  // Mốc "bây giờ" cho nhóm theo ngày và "5 phút trước": cập nhật mỗi phút là đủ.
  const now = useNow(60_000);
  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? conversations.filter((c) => c.title.toLowerCase().includes(q))
      : conversations;
    return groupByDate(list, now);
  }, [conversations, query, now]);

  return (
    <div className={cn("flex min-h-0 flex-col", className)}>
      <div className="flex items-center justify-between gap-2 px-3 pt-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <HistoryIcon className="size-4 text-primary" aria-hidden />
          Lịch sử
        </h2>
        <Button size="sm" variant="ghost" onClick={onNew} disabled={disabled} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">
          <PlusIcon aria-hidden />
          Mới
        </Button>
      </div>

      <div className="relative px-3 pt-2 pb-2">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-5.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Tìm trong lịch sử"
          aria-label="Tìm trong lịch sử trò chuyện"
          className="pl-8"
        />
      </div>

      <nav aria-label="Các cuộc trò chuyện" className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {groups.length === 0 ? (
          <p className="px-2 py-6 text-center text-sm text-muted-foreground">
            {error ?? (conversations.length ? "Không tìm thấy cuộc trò chuyện phù hợp." : "Chưa có cuộc trò chuyện nào.")}
          </p>
        ) : (
          groups.map((g) => (
            <section key={g.label} className="mt-2 first:mt-0">
              <h3 className="px-2 pb-1 text-xs font-medium text-muted-foreground">{g.label}</h3>
              <ul className="space-y-0.5">
                {g.items.map((c) => {
                  const active = c.id === activeId;
                  return (
                    <li key={c.id} className="group/item relative">
                      <button
                        type="button"
                        onClick={() => onOpen(c)}
                        disabled={disabled && !active}
                        aria-current={active ? "true" : undefined}
                        className={cn(
                          "flex w-full min-w-0 items-start gap-2 rounded-lg px-2 py-1.5 pr-8 text-left text-sm transition-colors outline-none",
                          "hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:opacity-50",
                          active && "bg-primary/10 text-primary hover:bg-primary/10",
                        )}
                      >
                        <MessageSquareTextIcon className="mt-0.5 size-4 shrink-0 opacity-70" aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-medium">{c.title}</span>
                          <span className="block truncate text-xs text-muted-foreground">
                            {relativeTime(c.updatedAt, now)}
                            {turnCountLabel(c) ? `, ${turnCountLabel(c)}` : null}
                          </span>
                        </span>
                      </button>
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        onClick={() => onDelete(c.id)}
                        disabled={disabled && active}
                        aria-label={`Xoá cuộc trò chuyện "${c.title}"`}
                        title="Xoá"
                        className="absolute top-1.5 right-1.5 text-muted-foreground opacity-0 group-hover/item:opacity-100 focus-visible:opacity-100 hover:text-destructive"
                      >
                        <Trash2Icon aria-hidden />
                      </Button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
        )}
      </nav>

      <div className="space-y-1.5 border-t px-3 py-2.5 text-xs text-muted-foreground">
        <p>{notice}</p>
        {error && conversations.length > 0 ? <p role="alert" className="mt-2 text-destructive">{error}</p> : null}
        {conversations.length ? (
          <button
            type="button"
            onClick={() => setConfirmClear(true)}
            disabled={disabled}
            className="font-medium text-destructive hover:underline disabled:opacity-50"
          >
            Xoá toàn bộ lịch sử
          </button>
        ) : null}
      </div>

      <AlertDialog open={confirmClear} onOpenChange={setConfirmClear}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Xoá toàn bộ lịch sử?</AlertDialogTitle>
            <AlertDialogDescription>
              {conversations.length} cuộc trò chuyện sẽ bị ẩn khỏi lịch sử tài khoản của bạn.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Thôi</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                onClear();
                setConfirmClear(false);
              }}
            >
              Xoá hết
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
