"use client";

// Chuông thông báo + popover trên top bar. Thông báo dựng từ incident (lib/notifications.ts); đã đọc / chưa đọc lưu trong
// localStorage nên giữ nguyên sau khi tải lại trang. Chấm đỏ trên chuông và cạnh tiêu đề tắt khi đã đọc.
import { BellIcon, CheckIcon, CircleHelpIcon, OctagonAlertIcon, ShieldQuestionIcon, UserRoundCogIcon, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useCallback, useMemo, useState, useSyncExternalStore } from "react";

import { buttonVariants } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  deriveNotifications,
  formatRelative,
  markAllRead,
  markRead,
  parseReadIds,
  READ_STORAGE_KEY,
  serializeReadIds,
  unreadCount,
  type NotificationKind,
} from "@/lib/notifications";
import type { Incident } from "@/lib/types";
import { cn } from "@/lib/utils";

const CHANGE_EVENT = "nicosight:notifications-read";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

const readStored = () => {
  try {
    return window.localStorage.getItem(READ_STORAGE_KEY);
  } catch {
    return null; // localStorage bị chặn: chỉ mất tính bền, không lỗi
  }
};

/** Tập id đã đọc (đồng bộ giữa các tab qua sự kiện storage). */
function useReadIds() {
  const raw = useSyncExternalStore(subscribe, readStored, () => null);
  const read = useMemo(() => parseReadIds(raw), [raw]);
  const save = useCallback((next: Set<string>) => {
    try {
      window.localStorage.setItem(READ_STORAGE_KEY, serializeReadIds(next));
    } catch {
      /* bỏ qua */
    }
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);
  return { read, save };
}

const KIND_STYLE: Record<NotificationKind, { icon: LucideIcon; className: string }> = {
  approval: { icon: ShieldQuestionIcon, className: "bg-warning/15 text-warning" },
  failed: { icon: OctagonAlertIcon, className: "bg-critical/15 text-critical" },
  resolved: { icon: CheckIcon, className: "bg-success/15 text-success" },
  uncertain: { icon: CircleHelpIcon, className: "bg-info/15 text-info" },
  needs_human: { icon: UserRoundCogIcon, className: "bg-info/15 text-info" },
};

export function NotificationsBell({ incidents }: { incidents: readonly Incident[] | null }) {
  const [open, setOpen] = useState(false);
  const { read, save } = useReadIds();
  const items = useMemo(() => deriveNotifications(incidents ?? []), [incidents]);
  const unread = unreadCount(items, read);
  const label = unread ? `Thông báo, ${unread} chưa đọc` : "Thông báo";

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        aria-label={label}
        title={label}
        className={cn(
          buttonVariants({ variant: "ghost", size: "icon-lg" }),
          // Màu và ô hover đồng bộ với menu Sidebar: chữ sidebar-foreground, nền xanh nhạt sidebar-accent, ô vuông 48px bo xl.
          // -mr-1.5 bù phần ô lớn hơn nút 36px để mép phải giữ nguyên vị trí cũ. Nhấn: phóng to nhẹ, nhả ra về cũ.
          "relative -mr-1.5 size-12 rounded-xl bg-transparent text-sidebar-foreground transition-[background-color,color,transform] duration-150 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground aria-expanded:bg-transparent aria-expanded:text-sidebar-foreground aria-expanded:hover:bg-sidebar-accent aria-expanded:hover:text-sidebar-accent-foreground active:scale-110 dark:hover:bg-sidebar-accent"
      )}
      >
        <BellIcon className="size-5" aria-hidden />
        {unread ? <span className="absolute top-3 right-3 size-2 rounded-full bg-critical ring-2 ring-background" aria-hidden /> : null}
      </PopoverTrigger>
      <PopoverContent>
        <div className="flex items-center justify-between gap-3 px-5 pt-4 pb-2">
          <h2 className="text-base font-semibold">Thông báo</h2>
          <button
            type="button"
            onClick={() => save(markAllRead(read, items))}
            disabled={unread === 0}
            className="rounded-md text-sm font-medium text-primary transition-colors hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:pointer-events-none disabled:text-muted-foreground disabled:opacity-60"
          >
            Đọc tất cả
          </button>
        </div>
        {items.length === 0 ? (
          <p className="px-5 pt-2 pb-6 text-sm text-muted-foreground">Chưa có thông báo nào.</p>
        ) : (
          <ul className="max-h-[min(28rem,70vh)] space-y-1 overflow-y-auto px-2 pb-3">
            {items.map((n) => {
              const { icon: Icon, className } = KIND_STYLE[n.kind];
              const isUnread = !read.has(n.id);
              return (
                <li key={n.id}>
                  <Link
                    href={n.href}
                    onClick={() => {
                      save(markRead(read, n.id));
                      setOpen(false);
                    }}
                    className="flex items-start gap-3 rounded-xl px-3 py-2.5 transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                  >
                    <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full", className)}>
                      <Icon className="size-[18px]" aria-hidden />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2">
                        <span className={cn("truncate text-sm", isUnread ? "font-semibold" : "font-medium")}>{n.title}</span>
                        {isUnread ? <span className="size-2 shrink-0 rounded-full bg-critical" role="img" aria-label="Chưa đọc" /> : null}
                      </span>
                      <span className="mt-0.5 block text-sm text-muted-foreground">{n.description}</span>
                      <span className="mt-1 block text-xs text-muted-foreground">{formatRelative(n.at)}</span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
