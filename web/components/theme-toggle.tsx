"use client";

// Chế độ sáng / tối (chọn ở trang Cài đặt). Lưu lựa chọn ở localStorage("theme"),
// script trong layout.tsx gắn class .dark trước khi vẽ để không nháy. Token .dark có sẵn trong globals.css.
import { useSyncExternalStore } from "react";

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

