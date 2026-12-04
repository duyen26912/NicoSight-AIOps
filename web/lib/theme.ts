// Lựa chọn giao diện (trang Cài đặt): chế độ sáng / tối / theo hệ thống và màu chủ đạo.
// Lưu ở localStorage; script "theme-init" trong app/layout.tsx đọc cùng khoá để áp trước khi vẽ.
// Màu của từng bảng nằm ở app/globals.css (:root = xanh, [data-accent] = đen / cam).

export const THEME_KEY = "theme";
export const ACCENT_KEY = "accent";

export type ThemeMode = "light" | "dark" | "system";
export type Accent = "blue" | "black" | "orange";

export const THEME_MODES: { value: ThemeMode; label: string }[] = [
  { value: "light", label: "Sáng" },
  { value: "dark", label: "Tối" },
  { value: "system", label: "Hệ thống" },
];

/** `swatch`: màu của chấm chọn trong Cài đặt (phải hiện đúng màu kể cả khi đang dùng bảng khác). */
export const ACCENTS: { value: Accent; label: string; swatch: string }[] = [
  { value: "blue", label: "Xanh", swatch: "#2563eb" },
  { value: "black", label: "Đen", swatch: "var(--swatch-black, #171717)" },
  { value: "orange", label: "Cam", swatch: "#f97316" },
];

/** Giá trị lạ hoặc chưa lưu → sáng. */
export function parseMode(stored: string | null): ThemeMode {
  return stored === "dark" || stored === "system" ? stored : "light";
}

/** Giá trị lạ hoặc chưa lưu → xanh. */
export function parseAccent(stored: string | null | undefined): Accent {
  return stored === "black" || stored === "orange" ? stored : "blue";
}

export function resolveDark(mode: ThemeMode, systemDark: boolean): boolean {
  return mode === "system" ? systemDark : mode === "dark";
}
