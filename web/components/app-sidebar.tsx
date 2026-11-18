"use client";

// Sidebar chính (theo ảnh mẫu): logo NicoSight + đường phân cách; menu theo nhóm (Overview / Operations) với active state rõ
// (nền xanh nhạt + chữ primary) và badge số incident đang mở; cuối sidebar (sát đáy, có phân cách phía trên):
// Help & Support và Log out. Thu gọn về icon trên desktop (Ctrl/⌘+B), thành Sheet trên mobile.
import { CircleHelpIcon, LogOutIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { HELP_URL, isNavActive, NAV_GROUPS } from "@/components/app-nav";
import { BrandMark, BrandWordmark } from "@/components/brand-logo";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar";
import { useAuth } from "@/lib/auth";

const ITEM = "h-9 gap-3 px-3 font-medium text-sidebar-foreground";

export function AppSidebar({ openIncidents }: { openIncidents: number | null }) {
  const pathname = usePathname();
  const { isMobile, setOpenMobile } = useSidebar();
  const { user, logout } = useAuth();
  const closeMobile = () => isMobile && setOpenMobile(false);

  return (
    <Sidebar collapsible="icon">
      {/* Logo + đường phân cách bên dưới — cao bằng top bar để đường kẻ nối liền với viền top bar */}
      <SidebarHeader className="h-(--app-header-height) justify-center border-b border-sidebar-border px-4 group-data-[collapsible=icon]:px-2">
        <Link
          href="/"
          aria-label="NicoSight — Tổng quan"
          className="flex items-center rounded-md outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandWordmark priority className="h-9 group-data-[collapsible=icon]:hidden" />
          <BrandMark className="hidden group-data-[collapsible=icon]:block" />
        </Link>
      </SidebarHeader>

      {/* Menu chính — flex-1 nên đẩy nhóm cuối xuống sát đáy, để khoảng trống ở giữa */}
      {/* Theo ảnh mẫu: giữa các nhóm không có đường kẻ, chỉ có nhãn nhóm */}
      <SidebarContent className="gap-2 pt-3">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <SidebarGroup className="px-3 group-data-[collapsible=icon]:px-2">
              <SidebarGroupLabel className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                {group.label}
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu className="gap-1">
                  {group.items.map((item) => {
                    const active = isNavActive(item.href, pathname);
                    const count = item.badge === "openIncidents" ? openIncidents : null;
                    return (
                      <SidebarMenuItem key={item.href}>
                        <SidebarMenuButton
                          isActive={active}
                          tooltip={item.label}
                          className={`${ITEM} data-active:font-semibold data-active:[&_svg]:text-sidebar-accent-foreground`}
                          render={<Link href={item.href} aria-current={active ? "page" : undefined} onClick={closeMobile} />}
                        >
                          <item.icon />
                          <span>{item.label}</span>
                        </SidebarMenuButton>
                        {count ? (
                          <SidebarMenuBadge
                            className="top-2! right-2 rounded-full bg-critical px-1.5 text-critical-foreground peer-hover/menu-button:text-critical-foreground peer-data-active/menu-button:text-critical-foreground"
                            aria-label={`${count} incident đang mở`}
                          >
                            {count}
                          </SidebarMenuBadge>
                        ) : null}
                      </SidebarMenuItem>
                    );
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          </div>
        ))}
      </SidebarContent>

      {/* Nhóm cuối sát đáy, phân cách phía trên */}
      <SidebarFooter className="border-t border-sidebar-border px-3 py-3 group-data-[collapsible=icon]:px-2">
        <SidebarMenu className="gap-1">
          <SidebarMenuItem>
            <SidebarMenuButton
              tooltip="Help & Support"
              className={ITEM}
              render={<a href={HELP_URL} target="_blank" rel="noopener noreferrer" onClick={closeMobile} />}
            >
              <CircleHelpIcon />
              <span>Help &amp; Support</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
          {user ? (
            <SidebarMenuItem>
              <SidebarMenuButton
                tooltip="Log out"
                className={`${ITEM} hover:text-destructive [&:hover_svg]:text-destructive`}
                onClick={() => {
                  closeMobile();
                  void logout();
                }}
              >
                <LogOutIcon />
                <span>Log out</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          ) : null}
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
