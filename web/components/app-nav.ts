// Menu chính của dashboard — dùng chung cho sidebar và breadcrumb ở top bar.
import { FlaskConicalIcon, LayoutDashboardIcon, ScrollTextIcon, SirenIcon, type LucideIcon } from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

export const NAV: NavItem[] = [
  { href: "/", label: "Tổng quan", icon: LayoutDashboardIcon },
  { href: "/incidents", label: "Incidents", icon: SirenIcon },
  { href: "/chaos", label: "Chaos", icon: FlaskConicalIcon },
  { href: "/audit", label: "Audit", icon: ScrollTextIcon },
];

export function isNavActive(href: string, pathname: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
