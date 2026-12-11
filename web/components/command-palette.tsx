"use client";

// Global Search trên top bar: ô tìm kiếm mở Command Palette (modal) gồm nhóm Pages (trang, sự cố, dịch vụ) và nhóm
// Actions (thao tác giao diện sẵn có). Mở bằng bấm hoặc Ctrl K / ⌘K; ↑ ↓ chọn, Enter chạy, Esc hoặc bấm ra ngoài đóng.
import { Dialog } from "@base-ui/react/dialog";
import {
  BookOpenIcon,
  LogOutIcon,
  MoonIcon,
  PanelLeftIcon,
  PauseIcon,
  PlayIcon,
  SearchIcon,
  ServerIcon,
  SunIcon,
  TriangleAlertIcon,
  type LucideIcon,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore, type KeyboardEvent } from "react";

import { DOCS_HREF, NAV } from "@/components/app-nav";
import { APPROVALS_HREF, dataEntries, matches, pageEntries } from "@/components/command-search";
import { STATUS_ICON } from "@/components/incident-badges";
import { useDarkMode } from "@/components/theme-toggle";
import { useSidebar } from "@/components/ui/sidebar";
import { useAuth } from "@/lib/auth";
import { useLiveUpdates } from "@/lib/live-updates";
import type { Incident } from "@/lib/types";
import { cn } from "@/lib/utils";

const PLACEHOLDER = "Tìm kiếm trang, sự cố, dịch vụ...";

interface Command {
  id: string;
  label: string;
  hint: string;
  icon: LucideIcon;
  run: () => void;
}

const noSubscribe = () => () => undefined;

/** Máy Mac hiện "⌘K", còn lại "Ctrl K" (server render theo "Ctrl K"). */
function useShortcutLabel(): string {
  return useSyncExternalStore(
    noSubscribe,
    () => (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"),
    () => "Ctrl K",
  );
}

function pageIcon(id: string, href: string): LucideIcon {
  if (href === APPROVALS_HREF) return STATUS_ICON.awaiting_approval;
  if (id.startsWith("incident:")) return TriangleAlertIcon;
  if (id.startsWith("service:")) return ServerIcon;
  return NAV.find((n) => n.href === href)?.icon ?? SearchIcon;
}

const KBD = "shrink-0 rounded-md border bg-muted px-1.5 py-0.5 font-sans text-xs text-muted-foreground";

export function CommandPalette({ incidents }: { incidents: Incident[] | null }) {
  const router = useRouter();
  const [dark, setDark] = useDarkMode();
  const { live, setLive } = useLiveUpdates();
  const { toggleSidebar } = useSidebar();
  const { user, logout } = useAuth();
  const shortcut = useShortcutLabel();

  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  const setPaletteOpen = (next: boolean) => {
    if (next) {
      setQuery("");
      setIndex(0);
    }
    setOpen(next);
  };

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k") return;
      e.preventDefault();
      setQuery("");
      setIndex(0);
      setOpen((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const found = dataEntries(incidents ?? [], query);
  const pages: Command[] = [
    ...pageEntries(user?.role).filter((p) => matches(query, p.label, p.keywords)),
    ...found.incidents,
    ...found.services,
  ].map((p) => ({ id: p.id, label: p.label, hint: p.hint, icon: pageIcon(p.id, p.href), run: () => router.push(p.href) }));

  const action = (id: string, label: string, keywords: string, icon: LucideIcon, run: () => void) => ({
    id: `action:${id}`,
    label,
    keywords,
    hint: "Hành động",
    icon,
    run,
  });
  const actions: Command[] = [
    action("theme", dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối", "theme dark light sang toi chuyen doi", dark ? SunIcon : MoonIcon, () =>
      setDark(!dark),
    ),
    action("live", live ? "Tạm dừng tự cập nhật" : "Bật tự cập nhật", "live pause cap nhat tam dung", live ? PauseIcon : PlayIcon, () => setLive(!live)),
    action("sidebar", "Thu gọn hoặc mở rộng menu", "sidebar menu", PanelLeftIcon, toggleSidebar),
    action("docs", "Mở tài liệu hướng dẫn", "help docs tai lieu huong dan tro giup", BookOpenIcon, () => router.push(DOCS_HREF)),
    ...(user ? [action("logout", "Đăng xuất", "logout sign out thoat", LogOutIcon, () => void logout())] : []),
  ].filter((a) => matches(query, a.label, a.keywords));

  const items = [...pages, ...actions];
  // Danh sách đổi theo lượt poll: kẹp chỉ số để mục đang chọn luôn nằm trong danh sách.
  const current = Math.min(index, Math.max(items.length - 1, 0));
  const optionId = (i: number) => `${listId}-${i}`;

  const select = (command: Command) => {
    setOpen(false);
    command.run();
  };

  const move = (next: number) => {
    setIndex(next);
    document.getElementById(optionId(next))?.scrollIntoView({ block: "nearest" });
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.nativeEvent.isComposing || !items.length) return; // đang gõ bộ gõ tiếng Việt: Enter chỉ chốt chữ
    if (e.key === "ArrowDown") {
      e.preventDefault();
      move((current + 1) % items.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      move((current - 1 + items.length) % items.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const command = items[current];
      if (command) select(command);
    }
  };

  const group = (title: string, list: Command[], offset: number) =>
    list.length ? (
      <div role="group" aria-label={title}>
        <p className="px-3 pt-3 pb-1 text-xs font-semibold tracking-wider text-primary uppercase" aria-hidden>
          {title}
        </p>
        {list.map((command, i) => {
          const at = offset + i;
          const active = at === current;
          return (
            <div
              key={command.id}
              id={optionId(at)}
              role="option"
              aria-selected={active}
              onMouseMove={() => setIndex(at)}
              onClick={() => select(command)}
              className={cn("flex h-10 cursor-pointer items-center gap-3 rounded-lg px-3 text-sm", active && "bg-sidebar-primary text-sidebar-primary-foreground")}
            >
              <command.icon className={cn("size-4 shrink-0", active ? "text-sidebar-primary-foreground" : "text-muted-foreground")} aria-hidden />
              <span className={cn("min-w-0 flex-1 truncate", active ? "font-medium" : "text-foreground")}>{command.label}</span>
              <span className={cn("shrink-0 text-xs", !active && "text-muted-foreground")}>{command.hint}</span>
            </div>
          );
        })}
      </div>
    ) : null;

  return (
    <Dialog.Root open={open} onOpenChange={setPaletteOpen}>
      <Dialog.Trigger
        aria-label={`Tìm kiếm (${shortcut})`}
        className="flex size-10 shrink-0 items-center justify-center gap-2.5 rounded-lg border bg-background sm:h-9 sm:w-auto sm:min-w-0 sm:flex-1 sm:justify-start sm:px-3 text-sm text-muted-foreground outline-none transition-colors hover:border-sidebar-accent-foreground/20 hover:bg-sidebar-accent hover:text-muted-foreground! focus-visible:ring-3 focus-visible:ring-ring/50 sm:max-w-90"
      >
        <SearchIcon className="size-4 shrink-0" aria-hidden />
        <span className="hidden min-w-0 flex-1 truncate text-left sm:block">{PLACEHOLDER}</span>
        <kbd className={cn(KBD, "hidden sm:inline")}>{shortcut}</kbd>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/40 transition-opacity duration-150 data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <Dialog.Popup
          initialFocus={inputRef}
          className="fixed top-[12vh] left-1/2 z-50 flex w-[calc(100%-2rem)] max-w-160 -translate-x-1/2 flex-col overflow-hidden rounded-2xl bg-popover text-popover-foreground shadow-lg ring-1 ring-primary/30 transition-opacity duration-150 outline-none data-ending-style:opacity-0 data-starting-style:opacity-0"
        >
          <Dialog.Title className="sr-only">Tìm kiếm toàn hệ thống</Dialog.Title>
          <div className="flex h-14 shrink-0 items-center gap-3 border-b px-4">
            <SearchIcon className="size-4 shrink-0 text-primary" aria-hidden />
            <input
              ref={inputRef}
              // Focus ngay khi ô xuất hiện (initialFocus của Dialog chạy trễ một nhịp, gõ nhanh sau Ctrl K sẽ rơi mất chữ).
              autoFocus
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setIndex(0);
              }}
              onKeyDown={onKeyDown}
              placeholder={PLACEHOLDER}
              role="combobox"
              aria-label="Từ khoá tìm kiếm"
              aria-expanded
              aria-controls={listId}
              aria-activedescendant={items.length ? optionId(current) : undefined}
              autoComplete="off"
              spellCheck={false}
              className="h-full min-w-0 flex-1 bg-transparent text-base caret-primary outline-none placeholder:text-muted-foreground"
            />
            <Dialog.Close aria-label="Đóng tìm kiếm" className={cn(KBD, "cursor-pointer outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50")}>
              Esc
            </Dialog.Close>
          </div>
          <div id={listId} role="listbox" aria-label="Kết quả" className="max-h-[min(60vh,28rem)] overflow-y-auto px-2 pb-2">
            {group("Pages", pages, 0)}
            {group("Actions", actions, pages.length)}
          </div>
          {items.length ? null : (
            <p role="status" className="px-5 pt-2 pb-6 text-center text-sm text-muted-foreground">
              Không có kết quả cho “{query.trim()}”
            </p>
          )}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
