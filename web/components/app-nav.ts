// Menu chính của dashboard — dùng chung cho sidebar (theo nhóm, như template) và tìm kiếm ở top bar.
import { BotIcon, BrainIcon, CircleDollarSignIcon, FlaskConicalIcon,LayoutDashboardIcon, ScrollTextIcon, SettingsIcon, TriangleAlertIcon, type LucideIcon } from "lucide-react";

import { NAV_VI } from "@/lib/i18n";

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

// Nhóm theo ảnh mẫu sidebar (Tổng quan / Vận hành); chỉ gồm các trang có thật.
export const NAV_GROUPS: NavGroup[] = [
  {
    label: NAV_VI.groupOverview,
    items: [
      { href: "/", label: NAV_VI.dashboard, icon: LayoutDashboardIcon },
      { href: "/audit", label: NAV_VI.audit, icon: ScrollTextIcon },
      { href: "/finops", label: NAV_VI.finops, icon: CircleDollarSignIcon },
    ],
  },
  {
    label: NAV_VI.groupOperations,
    items: [
      { href: "/incidents", label: NAV_VI.incidents, icon: TriangleAlertIcon, badge: "openIncidents" },
      { href: "/agent", label: NAV_VI.agent, icon: BotIcon },
      { href: "/memory", label: NAV_VI.memory, icon: BrainIcon },
    ],
  },
];

/** Công cụ thử nghiệm (không phải việc vận hành hằng ngày): nằm gần cuối sidebar, ngay trên Trợ giúp. */
export const LAB_NAV: NavItem[] = [{ href: "/chaos", label: NAV_VI.chaos, icon: FlaskConicalIcon }];

/** Cài đặt: mở từ menu Tài khoản ở cuối sidebar (không nằm trong nhóm menu). */
export const SETTINGS_NAV: NavItem = { href: "/settings", label: NAV_VI.settings, icon: SettingsIcon };

/** Mọi trang có tên — tìm kiếm ở top bar tra cứu ở đây. */
export const NAV: NavItem[] = [...NAV_GROUPS.flatMap((g) => g.items), ...LAB_NAV, SETTINGS_NAV];

/** Hướng dẫn sử dụng + liên hệ nhóm (README dự án — MVP-14: thông tin nhóm, luồng demo, chạy local). */
export const HELP_URL = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060#readme";

export function isNavActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
