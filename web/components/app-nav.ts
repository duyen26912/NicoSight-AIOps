// Menu chính của dashboard — dùng chung cho sidebar (theo nhóm, như template) và breadcrumb ở top bar.
import { BotIcon, FlaskConicalIcon, LayoutDashboardIcon, ScrollTextIcon, SettingsIcon, TriangleAlertIcon, type LucideIcon } from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Hiện số incident đang mở cạnh mục (badge đỏ). */
  badge?: "openIncidents";
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

// Nhóm theo ảnh mẫu sidebar (Overview / Operations); chỉ gồm các trang có thật.
export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [
      { href: "/", label: "Tổng quan", icon: LayoutDashboardIcon },
      { href: "/audit", label: "Audit Logs", icon: ScrollTextIcon },
    ],
  },
  {
    label: "Operations",
    items: [
      { href: "/incidents", label: "Incidents", icon: TriangleAlertIcon, badge: "openIncidents" },
      { href: "/chaos", label: "Chaos Experiments", icon: FlaskConicalIcon },
      { href: "/agent", label: "AI Agent", icon: BotIcon },
    ],
  },
];

/** Cài đặt: mở từ menu Tài khoản ở cuối sidebar (không nằm trong nhóm menu). */
export const SETTINGS_NAV: NavItem = { href: "/settings", label: "Cài đặt", icon: SettingsIcon };

/** Mọi trang có tên — breadcrumb ở top bar tra cứu ở đây. */
export const NAV: NavItem[] = [...NAV_GROUPS.flatMap((g) => g.items), SETTINGS_NAV];

/** Hướng dẫn sử dụng + liên hệ nhóm (README dự án — MVP-14: thông tin nhóm, luồng demo, chạy local). */
export const HELP_URL = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060#readme";

export function isNavActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
