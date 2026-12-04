"use client";

// Chế độ sáng / tối / hệ thống và màu chủ đạo (chọn ở trang Cài đặt, khoá lưu ở lib/theme.ts).
// Script trong layout.tsx gắn class .dark và data-accent trước khi vẽ để không nháy; token ở globals.css.
import { MoonIcon, SunIcon } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";

import { buttonVariants } from "@/components/ui/button";
import { ACCENT_KEY, parseAccent, parseMode, resolveDark, THEME_KEY, type Accent, type ThemeMode } from "@/lib/theme";
import { cn } from "@/lib/utils";

const CHANGE_EVENT = "theme-change";
const SYSTEM_DARK = "(prefers-color-scheme: dark)";

/** Theo dõi class .dark, data-accent trên <html> và sự kiện đổi lựa chọn. */
function subscribe(onChange: () => void) {
  const obs = new MutationObserver(onChange);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-accent"] });
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    obs.disconnect();
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function save(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {}
}

function setThemeMode(mode: ThemeMode) {
  save(THEME_KEY, mode);
  document.documentElement.classList.toggle("dark", resolveDark(mode, window.matchMedia(SYSTEM_DARK).matches));
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function setDarkMode(next: boolean) {
  setThemeMode(next ? "dark" : "light");
}

function setAccent(accent: Accent) {
  save(ACCENT_KEY, accent);
  document.documentElement.dataset.accent = accent;
}

/** [đang tối?, đổi chế độ] — nút ở top bar và bảng lệnh dùng. */
export function useDarkMode(): [boolean, (next: boolean) => void] {
  const dark = useSyncExternalStore(subscribe, () => document.documentElement.classList.contains("dark"), () => false);
  return [dark, setDarkMode];
}

/** [chế độ đã chọn, đổi chế độ] — trang Cài đặt dùng. */
export function useThemeMode(): [ThemeMode, (next: ThemeMode) => void] {
  const mode = useSyncExternalStore(subscribe, () => parseMode(read(THEME_KEY)), (): ThemeMode => "light");
  return [mode, setThemeMode];
}

/** [màu chủ đạo, đổi màu] — trang Cài đặt dùng. */
export function useAccent(): [Accent, (next: Accent) => void] {
  const accent = useSyncExternalStore(subscribe, () => parseAccent(document.documentElement.dataset.accent), (): Accent => "blue");
  return [accent, setAccent];
}

/**
 * Áp lại lựa chọn đã lưu sau khi hydrate (React dựng lại cây khi lệch hydrate sẽ xoá class / data-accent mà script
 * đầu trang gắn); chế độ "Hệ thống" thì đổi theo khi hệ điều hành đổi sáng / tối.
 */
function useStoredTheme() {
  useEffect(() => {
    const media = window.matchMedia(SYSTEM_DARK);
    const apply = () => {
      const root = document.documentElement;
      root.classList.toggle("dark", resolveDark(parseMode(read(THEME_KEY)), media.matches));
      root.dataset.accent = parseAccent(read(ACCENT_KEY));
    };
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);
}


/** Nút đổi sáng / tối ở top bar: chỉ hiện icon của chế độ hiện tại (Moon khi đang sáng, Sun khi đang tối). Style y hệt chuông thông báo. */
export function ThemeToggle() {
  const [dark, setDark] = useDarkMode();
  useStoredTheme();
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
