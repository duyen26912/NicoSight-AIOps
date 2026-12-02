"use client";

// Chế độ sáng / tối (chọn ở trang Cài đặt). Lưu lựa chọn ở localStorage("theme"),
// script trong layout.tsx gắn class .dark trước khi vẽ để không nháy. Token .dark có sẵn trong globals.css.
import { MoonIcon, SunIcon } from "lucide-react";
import { useSyncExternalStore } from "react";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const THEME_KEY = "theme";

/** Theo dõi class .dark trên <html> (đổi ở trang Cài đặt hoặc script đầu trang). */
function subscribe(onChange: () => void) {
  const obs = new MutationObserver(onChange);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => obs.disconnect();
}

function setDarkMode(next: boolean) {
  document.documentElement.classList.toggle("dark", next);
  try {
    localStorage.setItem(THEME_KEY, next ? "dark" : "light");
  } catch {}
}

/** [đang tối?, đổi chế độ] — trang Cài đặt dùng. */
export function useDarkMode(): [boolean, (next: boolean) => void] {
  const dark = useSyncExternalStore(subscribe, () => document.documentElement.classList.contains("dark"), () => false);
  return [dark, setDarkMode];
}


/** Nút đổi sáng / tối ở top bar: chỉ hiện icon của chế độ hiện tại (Moon khi đang sáng, Sun khi đang tối). Style y hệt chuông thông báo. */
export function ThemeToggle() {
  const [dark, setDark] = useDarkMode();
  const label = dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối";
  const Icon = dark ? SunIcon : MoonIcon;
  return (
    <button
      type="button"
      onClick={() => setDark(!dark)}
      aria-label={label}
      title={label}
      className={cn(
        buttonVariants({ variant: "ghost", size: "icon-lg" }),
        "size-12 rounded-xl bg-transparent text-sidebar-foreground transition-[background-color,color,transform] duration-150 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground active:scale-110 dark:hover:bg-sidebar-accent"
      )}
    >
      <Icon className="size-5" aria-hidden />
    </button>
  );
}
