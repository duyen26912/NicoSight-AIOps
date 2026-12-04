// "Nguồn tham khảo" (G4-13, F9): hàm thuần để nhóm rca.citations theo loại nguồn.
import type { Citation, KnowledgeSource } from "@/lib/types";

import { postMortemHref } from "./detail-view";

/** Thứ tự nhóm trên trang chi tiết. */
export const CITATION_ORDER: KnowledgeSource[] = ["runbook", "train_incident", "rejection", "postmortem"];

export function postMortemCitationHref(ref: string): string | null {
  const id = /^pm-(inc-[a-zA-Z0-9][a-zA-Z0-9_-]*)(?:#.*)?$/.exec(ref)?.[1];
  return id ? postMortemHref(id) : null;
}

export interface CitationGroup {
  source: KnowledgeSource;
  items: Citation[];
}

/** Chỉ trả nhóm có tài liệu; trong nhóm giữ thứ tự backend. `citations` thiếu (RCA cũ trước G4-08) → rỗng. */
export function groupCitations(citations: Citation[] | undefined): CitationGroup[] {
  return CITATION_ORDER.map((source) => ({ source, items: (citations ?? []).filter((c) => c.source === source) })).filter(
    (g) => g.items.length > 0,
  );
}

/**
 * Tiêu đề citation runbook có dạng "Tên runbook · Tên mục" → tách hai phần để hiện hai dòng.
 * Không có tiêu đề → dùng ref.
 */
export function citationHeading(c: Pick<Citation, "title" | "ref">): { title: string; section: string | null } {
  const [title, ...rest] = c.title.split(" · ");
  return { title: title.trim() || c.ref, section: rest.join(", ").trim() || null };
}
