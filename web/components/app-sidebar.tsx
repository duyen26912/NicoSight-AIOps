"use client";

// Sidebar chính (theo ảnh mẫu): logo NicoSight; menu theo nhóm (Overview / Operations), mục đang chọn là viên thuốc primary,
// badge số incident đang mở; cuối sidebar: Help & Support và menu Tài khoản (Cài đặt, Đăng xuất).
// Thu gọn về icon trên desktop (Ctrl/⌘+B), thành Sheet trên mobile.
import { ChevronsUpDownIcon, CircleHelpIcon, LogOutIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { HELP_URL, isNavActive, NAV_GROUPS, SETTINGS_NAV } from "@/components/app-nav";
import { BrandMark } from "@/components/brand-logo";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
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
import { ROLE_LABEL, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const ITEM = "h-10 gap-3 rounded-full px-4 font-medium text-sidebar-foreground [&_svg]:size-5 group-data-[collapsible=icon]:size-8! group-data-[collapsible=icon]:p-2! group-data-[collapsible=icon]:[&_svg]:size-4";
// Mục đang chọn: viên thuốc tô màu primary, chữ trắng (theo ảnh mẫu FinSet).
const ACTIVE = "data-active:bg-sidebar-primary data-active:font-semibold data-active:text-sidebar-primary-foreground data-active:shadow-sm hover:data-active:bg-sidebar-primary/90 hover:data-active:text-sidebar-primary-foreground";

/** Nút Tài khoản ở đáy sidebar: avatar + tên + vai trò; mở menu Cài đặt / Đăng xuất. Thu gọn: chỉ còn avatar. */
function AccountMenu({ active, onNavigate }: { active: boolean; onNavigate: () => void }) {
  const { user, logout } = useAuth();
  if (!user) return null;
  const name = user.display_name || user.username;
  const initials = user.username.replace(/[^a-z0-9]/gi, "").slice(0, 2).toUpperCase() || "?";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={`Tài khoản ${user.username}`}
        className={cn(
          "mt-2 flex w-full items-center gap-2.5 rounded-full bg-background p-1.5 pr-3 text-left ring-1 ring-sidebar-border transition-colors outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring data-popup-open:bg-sidebar-accent",
          active && "ring-2 ring-sidebar-primary",
          "group-data-[collapsible=icon]:size-8 group-data-[collapsible=icon]:p-0 group-data-[collapsible=icon]:ring-0",
        )}
      >
        <Avatar className="size-8 shrink-0">
          <AvatarFallback className="bg-primary/10 text-xs font-semibold text-primary">{initials}</AvatarFallback>
        </Avatar>
        <span className="flex min-w-0 flex-1 flex-col leading-tight group-data-[collapsible=icon]:hidden">
          <span className="truncate text-sm font-semibold text-sidebar-foreground">{name}</span>
          <span className="truncate text-xs text-muted-foreground">Tài khoản · {ROLE_LABEL[user.role]}</span>
        </span>
        <ChevronsUpDownIcon className="size-4 shrink-0 text-muted-foreground group-data-[collapsible=icon]:hidden" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" sideOffset={8} className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel>
            Đăng nhập: <span className="font-mono text-foreground">{user.username}</span>
            <br />
            Vai trò: <span className="text-foreground">{ROLE_LABEL[user.role]}</span>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem render={<Link href={SETTINGS_NAV.href} onClick={onNavigate} />}>
          <SETTINGS_NAV.icon />
          {SETTINGS_NAV.label}
        </DropdownMenuItem>
        <DropdownMenuItem
          variant="destructive"
          onClick={() => {
            onNavigate();
            void logout();
          }}
        >
          <LogOutIcon />
          Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function AppSidebar({ openIncidents }: { openIncidents: number | null }) {
  const pathname = usePathname();
  const { isMobile, setOpenMobile } = useSidebar();
  const { user } = useAuth();
  const closeMobile = () => isMobile && setOpenMobile(false);

  return (
    <Sidebar collapsible="icon">
      {/* Logo: biểu tượng (ảnh nền trong suốt) + chữ Nico (foreground) + Sight (primary), căn giữa theo chiều dọc với biểu tượng.
          Thu gọn: chỉ còn biểu tượng. */}
      <SidebarHeader className="h-(--app-header-height) justify-center px-5 group-data-[collapsible=icon]:px-2">
        <Link
          href="/"
          aria-label="NicoSight — Tổng quan"
          className="flex items-center gap-2.5 rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandMark priority className="size-10 shrink-0 group-data-[collapsible=icon]:size-8" />
          <span className="font-brand text-xl leading-none font-extrabold tracking-tight text-primary group-data-[collapsible=icon]:hidden">
            {/* "Nico" đen trên nền sáng, trắng trên nền tối; "Sight" màu primary. */}
            <span className="text-foreground">Nico</span>Sight
          </span>
        </Link>
      </SidebarHeader>

      {/* Menu chính — flex-1 nên đẩy nhóm cuối xuống sát đáy, để khoảng trống ở giữa */}
      {/* Theo ảnh mẫu: giữa các nhóm không có đường kẻ, chỉ có nhãn nhóm */}
      <SidebarContent className="gap-2 pt-2">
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
                          className={`${ITEM} ${ACTIVE}`}
                          render={<Link href={item.href} aria-current={active ? "page" : undefined} onClick={closeMobile} />}
                        >
                          <item.icon />
                          <span>{item.label}</span>
                        </SidebarMenuButton>
                        {count ? (
                          <SidebarMenuBadge
                            className="top-2.5! right-3 rounded-full bg-critical px-1.5 text-critical-foreground peer-hover/menu-button:text-critical-foreground peer-data-active/menu-button:text-critical-foreground"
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

      {/* Cuối sidebar: Help & Support và menu Tài khoản (Cài đặt, Đăng xuất). */}
      <SidebarFooter className="px-3 pt-3 pb-5 group-data-[collapsible=icon]:px-2">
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
        </SidebarMenu>
        {user ? <AccountMenu active={isNavActive(SETTINGS_NAV.href, pathname)} onNavigate={closeMobile} /> : null}
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
