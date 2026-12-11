// Điều hướng trang Tài liệu (G7-06): hàm thuần để test được không cần render.

/** Chương đang mở từ `?c=`: chấp nhận "2" hoặc "02"; sai / thiếu → chương đầu. */
export function resolveChapterId(param: string | null | undefined, ids: readonly string[]): string {
  const raw = (param ?? "").trim();
  const padded = /^\d$/.test(raw) ? `0${raw}` : raw;
  return ids.includes(padded) ? padded : ids[0];
}

/** Chương trước / sau (null ở hai đầu). */
export function neighbours(id: string, ids: readonly string[]): { prev: string | null; next: string | null } {
  const i = ids.indexOf(id);
  return { prev: i > 0 ? ids[i - 1] : null, next: i >= 0 && i < ids.length - 1 ? ids[i + 1] : null };
}

/** Đường dẫn tới một chương. */
export const chapterHref = (id: string): string => `/docs?c=${id}`;
