// Menu chính của dashboard — dùng chung cho sidebar (theo nhóm, như template) và breadcrumb ở top bar.
import { FlaskConicalIcon, HouseIcon, ScrollTextIcon, SirenIcon, type LucideIcon } from "lucide-react";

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

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Workspace",
    items: [
      { href: "/", label: "Tổng quan", icon: HouseIcon },
      { href: "/incidents", label: "Incidents", icon: SirenIcon, badge: "openIncidents" },
    ],
  },
  {
    label: "Operations",
    items: [
      { href: "/chaos", label: "Chaos Experiments", icon: FlaskConicalIcon },
      { href: "/audit", label: "Audit Logs", icon: ScrollTextIcon },
    ],
  },
];

export const NAV: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

export function isNavActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
