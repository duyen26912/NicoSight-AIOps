// Chế độ xem trang chi tiết incident (G5-33): "NicoSight" (mặc định: tiến trình, kết luận, quyết định, ảnh hưởng, hỏi
// nhanh) và "Chi tiết kỹ thuật" (các tab điều tra). Giữ trên URL để gửi link: `?view=tech&tab=evidence`.
// Thuần, không UI — có unit test.
//
// Deep link cũ vẫn chạy:
//   #quyet-dinh       (nút Duyệt ở Tổng quan dashboard) → chế độ NicoSight (nút Duyệt nằm ngay đầu trang)
//   #proposal-{id}    (dashboard insights)              → Chi tiết kỹ thuật, tab Đề xuất (card đề xuất tự cuộn tới id)

export type DetailView = "nico" | "tech";

export const TECH_TABS = [
  "overview",
  "proposals",
  "suspects",
  "analysis",
  "trace",
  "alerts",
  "evidence",
  "sources",
  "timeline",
  "postmortem",
] as const;

export type DetailTab = (typeof TECH_TABS)[number];

export interface DetailLocation {
  view: DetailView;
  tab: DetailTab;
}

const isTab = (t: string | null): t is DetailTab => !!t && (TECH_TABS as readonly string[]).includes(t);

/** Đọc chế độ + tab từ query (và hash cho link cũ). Giá trị lạ → mặc định (NicoSight, tab Tổng quan). */
export function parseDetailLocation(params: Pick<URLSearchParams, "get">, hash = ""): DetailLocation {
  const view = params.get("view");
  const tab = params.get("tab");
  if (view === "tech") return { view: "tech", tab: isTab(tab) ? tab : "overview" };
  if (!view && hash.startsWith("#proposal-")) return { view: "tech", tab: "proposals" };
  return { view: "nico", tab: "overview" };
}

/** Query cho một vị trí, giữ các tham số khác. NicoSight → bỏ view / tab; tab Tổng quan → bỏ tab. */
export function detailQuery(current: Pick<URLSearchParams, "toString">, loc: DetailLocation): string {
  const next = new URLSearchParams(current.toString());
  if (loc.view === "nico") {
    next.delete("view");
    next.delete("tab");
  } else {
    next.set("view", "tech");
    if (loc.tab === "overview") next.delete("tab");
    else next.set("tab", loc.tab);
  }
  const qs = next.toString();
  return qs ? `?${qs}` : "";
}

export function postMortemHref(incidentId: string): string {
  return `/incidents/${encodeURIComponent(incidentId)}?view=tech&tab=postmortem`;
}
