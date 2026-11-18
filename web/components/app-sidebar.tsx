"use client";

// Sidebar chính (template Dashboard): logo NicoSight, menu theo nhóm (Workspace / Operations), active state rõ
// (nền xanh nhạt + chữ primary), badge số incident đang mở; thu gọn về icon trên desktop (Ctrl/⌘+B), Sheet trên mobile.
import Link from "next/link";
import { usePathname } from "next/navigation";

import { isNavActive, NAV_GROUPS } from "@/components/app-nav";
import { BrandMark, BrandWordmark } from "@/components/brand-logo";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  SidebarSeparator,
  useSidebar,
} from "@/components/ui/sidebar";

export function AppSidebar({ openIncidents }: { openIncidents: number | null }) {
  const pathname = usePathname();
  const { isMobile, setOpenMobile } = useSidebar();

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="h-16 justify-center px-4 group-data-[collapsible=icon]:px-2">
        <Link
          href="/"
          aria-label="NicoSight — Tổng quan"
          className="flex items-center rounded-md outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandWordmark priority className="h-9 group-data-[collapsible=icon]:hidden" />
          <BrandMark className="hidden group-data-[collapsible=icon]:block" />
        </Link>
      </SidebarHeader>
      <SidebarContent className="gap-1 pt-2">
        {NAV_GROUPS.map((group, gi) => (
          <div key={group.label}>
            {gi > 0 ? <SidebarSeparator className="mx-4 my-2 group-data-[collapsible=icon]:mx-2" /> : null}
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
                          className="h-10 gap-3 px-3 font-medium text-sidebar-foreground data-active:font-semibold data-active:[&_svg]:text-sidebar-accent-foreground"
                          render={
                            <Link
                              href={item.href}
                              aria-current={active ? "page" : undefined}
                              onClick={() => isMobile && setOpenMobile(false)}
                            />
                          }
                        >
                          <item.icon />
                          <span>{item.label}</span>
                        </SidebarMenuButton>
                        {count ? (
                          <SidebarMenuBadge
                            className="top-2.5! right-2 rounded-full bg-critical px-1.5 text-critical-foreground peer-hover/menu-button:text-critical-foreground peer-data-active/menu-button:text-critical-foreground"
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
      <SidebarRail />
    </Sidebar>
  );
}
