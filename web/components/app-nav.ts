// Menu chính của dashboard — dùng chung cho sidebar (theo nhóm) và tìm kiếm ở top bar.
// Tổng quan đứng riêng · Vận hành (luồng xử lý incident, trợ lý) · Quản trị (audit, chi phí) · Thử nghiệm (chaos, đánh giá).
import {
  BotIcon,
  BrainIcon,
  ChartColumnIcon,
  CircleDollarSignIcon,
  ClipboardCheckIcon,
  FlaskConicalIcon,
  LayoutDashboardIcon,
  ScrollTextIcon,
  SettingsIcon,
  TriangleAlertIcon,
  type LucideIcon,
} from "lucide-react";

import { NAV_VI } from "@/lib/i18n";
import type { Role } from "@/lib/types";

/** Trang Phê duyệt (mục Phê duyệt, G5-41). */
export const APPROVALS_HREF = "/approvals";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  /** openIncidents: số incident đang mở (đỏ); awaitingApproval: số incident chờ duyệt đề xuất. */
  badge?: "openIncidents" | "awaitingApproval";
  /** Chỉ các vai trò này thấy mục (sidebar + tìm kiếm); bỏ trống = mọi vai trò. Không phải kiểm quyền: backend vẫn kiểm. */
  roles?: readonly Role[];
}

export interface NavGroup {
  /** null: không có tiêu đề nhóm (Tổng quan đứng riêng). */
  label: string | null;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  { label: null, items: [{ href: "/dashboard", label: NAV_VI.dashboard, icon: LayoutDashboardIcon }] },
  {
    label: NAV_VI.groupOperations,
    items: [
      { href: "/incidents", label: NAV_VI.incidents, icon: TriangleAlertIcon, badge: "openIncidents" },
      // Chỉ Team Lead duyệt; SRE theo dõi đề xuất của mình ở trang incident nên không cần mục này.
      { href: APPROVALS_HREF, label: NAV_VI.approvals, icon: ClipboardCheckIcon, badge: "awaitingApproval", roles: ["lead"] },
      { href: "/agent", label: NAV_VI.agent, icon: BotIcon },
      { href: "/memory", label: NAV_VI.memory, icon: BrainIcon },
    ],
  },
  {
    label: NAV_VI.groupAdmin,
    items: [
      { href: "/audit", label: NAV_VI.audit, icon: ScrollTextIcon },
      { href: "/finops", label: NAV_VI.finops, icon: CircleDollarSignIcon },
    ],
  },
  {
    label: NAV_VI.groupLab,
    items: [
      { href: "/chaos", label: NAV_VI.chaos, icon: FlaskConicalIcon },
      { href: "/eval", label: NAV_VI.evaluation, icon: ChartColumnIcon }, // G5-45: benchmark RCAEval, live, safety
    ],
  },
];

/** Mục hiện cho vai trò này. Chưa biết vai trò (đang tải phiên) → ẩn mục giới hạn vai trò. */
export const visibleFor = (item: NavItem, role: Role | null | undefined): boolean =>
  !item.roles || (!!role && item.roles.includes(role));

/** Cài đặt: mở từ menu Tài khoản ở cuối sidebar (không nằm trong nhóm menu). */
export const SETTINGS_NAV: NavItem = { href: "/settings", label: NAV_VI.settings, icon: SettingsIcon };

/** Mọi trang có tên — tìm kiếm ở top bar tra cứu ở đây. */
export const NAV: NavItem[] = [...NAV_GROUPS.flatMap((g) => g.items), SETTINGS_NAV];

/** Hướng dẫn sử dụng + liên hệ nhóm (README dự án — MVP-14: thông tin nhóm, luồng demo, chạy local). */
export const HELP_URL = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060#readme";

/**
 * Mục đang mở. Mục có query chỉ sáng khi đủ mọi tham số của nó; khi đó mục cùng đường dẫn không có
 * query (Incident) không sáng. `search` null (chưa đọc được query) = so theo đường dẫn.
 */
export function isNavActive(href: string, pathname: string, search: URLSearchParams | null = null): boolean {
  const [path, query] = href.split("?");
  if (query) {
    if (pathname !== path || !search) return false;
    return [...new URLSearchParams(query)].every(([k, v]) => search.get(k) === v);
  }
  if (!(pathname === path || pathname.startsWith(`${path}/`))) return false;
  // Đang ở một mục có query cùng đường dẫn (vd. /incidents?status=awaiting_approval) → mục đó sáng thay.
  return !NAV.some((n) => n.href !== href && n.href.startsWith(`${path}?`) && isNavActive(n.href, pathname, search));
}

/**
 * G6-28: trang mở sau khi chuyển tài khoản. Giữ trang đang mở (kể cả query), trừ mục menu chỉ dành cho vai trò khác
 * (vd. Phê duyệt khi chuyển sang SRE) → về Tổng quan.
 */
export function pathAfterSwitch(pathname: string, search: string, role: Role): string {
  const item = NAV.find((n) => n.roles && isNavActive(n.href, pathname));
  return item && !visibleFor(item, role) ? "/dashboard" : `${pathname}${search}`;
}
