// Phần thuần của Global Search (Command Palette): danh sách trang, kết quả sự cố / dịch vụ và cách lọc theo từ khoá.
// Chỉ đọc dữ liệu đã có ở client (menu + GET /incidents mà khung ứng dụng đang poll), không gọi thêm API.
import { APPROVALS_HREF, NAV, visibleFor } from "@/components/app-nav";
import { incidentSummary } from "@/components/incident-display";
import type { Incident, Role } from "@/lib/types";

export interface PageEntry {
  id: string;
  label: string;
  href: string;
  /** Chữ nhỏ bên phải: loại kết quả. */
  hint: string;
  /** Từ khoá tìm thêm ngoài nhãn (tên tiếng Anh, đường dẫn…). */
  keywords: string;
}

/** Số sự cố / dịch vụ tối đa hiện cho một từ khoá. */
export const DATA_LIMIT = 5;

export { APPROVALS_HREF };

const PAGE_KEYWORDS: Record<string, string> = {
  "/dashboard": "tong quan overview dashboard",
  "/audit": "audit log nhat ky",
  "/finops": "finops chi phi llm ngan sach cost",
  "/incidents": "incident su co danh sach",
  [APPROVALS_HREF]: "approval phe duyet cho duyet proposal de xuat",
  "/chaos": "chaos thu nghiem",
  "/agent": "ai agent chat tro ly",
  "/memory": "knowledge runbook kho tri thuc memory",
  "/settings": "settings cai dat giao dien",
};

/** Mọi trang có thật trong menu mà vai trò này thấy (vd. "Phê duyệt" chỉ Team Lead), theo thứ tự sidebar. */
export function pageEntries(role: Role | null | undefined): PageEntry[] {
  return NAV.filter((n) => visibleFor(n, role)).map((n) => ({
    id: n.href === APPROVALS_HREF ? "page:approvals" : `page:${n.href}`,
    label: n.label,
    href: n.href,
    hint: "Trang",
    keywords: PAGE_KEYWORDS[n.href] ?? "",
  }));
}

/** Bỏ dấu tiếng Việt và hoa / thường để gõ "su co" vẫn khớp "Sự cố". */
export function fold(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/đ/gi, "d")
    .toLowerCase();
}

/** Khớp khi mọi từ của từ khoá đều xuất hiện trong chuỗi (không cần liền nhau). Từ khoá rỗng khớp tất cả. */
export function matches(query: string, ...fields: string[]): boolean {
  const haystack = fold(fields.join(" "));
  return fold(query)
    .split(/\s+/)
    .every((word) => haystack.includes(word));
}

/** Sự cố và dịch vụ khớp từ khoá; chưa gõ gì thì không liệt kê. */
export function dataEntries(incidents: Incident[], query: string): { incidents: PageEntry[]; services: PageEntry[] } {
  if (!query.trim()) return { incidents: [], services: [] };
  const found = incidents
    .filter((i) => matches(query, i.id, incidentSummary(i) ?? "", i.root_cause ?? "", ...i.services))
    .sort((a, b) => Date.parse(b.opened_at) - Date.parse(a.opened_at))
    .slice(0, DATA_LIMIT)
    .map((i): PageEntry => {
      const summary = incidentSummary(i);
      return {
        id: `incident:${i.id}`,
        label: summary ? `${summary} (${i.id})` : i.id,
        href: `/incidents/${encodeURIComponent(i.id)}`,
        hint: "Sự cố",
        keywords: "",
      };
    });
  const names = new Set(incidents.flatMap((i) => (i.root_cause ? [i.root_cause, ...i.services] : i.services)));
  const services = [...names]
    .filter((s) => matches(query, s))
    .sort()
    .slice(0, DATA_LIMIT)
    .map((s): PageEntry => ({
      id: `service:${s}`,
      label: s,
      href: `/incidents?service=${encodeURIComponent(s)}`,
      hint: "Dịch vụ",
      keywords: "",
    }));
  return { incidents: found, services };
}
