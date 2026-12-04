"use client";

// Sidebar chính (kiểu Langfuse): logo NicoSight; menu theo nhóm (Tổng quan / Vận hành / Quản trị / Thử nghiệm, G5-36),
// Mục đang chọn nền xám nhạt chữ đậm, badge số incident đang mở và số chờ duyệt.
// Cuối sidebar: Có gì mới, Trợ giúp và menu Tài khoản (Cài đặt, Đăng xuất).
// Thu gọn về icon trên desktop (nút trên đầu sidebar hoặc Ctrl/⌘+B), thành Sheet trên mobile.
import { AlignJustifyIcon, ChevronsUpDownIcon, CircleHelpIcon, HistoryIcon, LogOutIcon, SidebarCloseIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { HELP_URL, isNavActive, NAV_GROUPS, SETTINGS_NAV, type NavItem } from "@/components/app-nav";
import { BrandMark } from "@/components/brand-logo";
import { ChangelogDrawer } from "@/components/changelog-drawer";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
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
import { ACCOUNT_ROLE_LABEL, accountName } from "@/lib/account-name";
import { ROLE_LABEL, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

// Hàng menu gọn 36px, icon 16px, chữ 14px; thu gọn: nền là ô vuông bo góc 40px, chữ chỉ còn cho trình đọc màn hình.
const ITEM = "h-9 gap-2.5 rounded-lg px-3 text-sm font-medium text-sidebar-foreground [&_svg]:size-4 group-data-[collapsible=icon]:size-10! group-data-[collapsible=icon]:[&_svg]:size-[18px] group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:gap-0 group-data-[collapsible=icon]:p-0! group-data-[collapsible=icon]:[&>span]:sr-only";
// Thu gọn (80px): bỏ lề ngang, ô 40px nằm giữa rail.
const RAIL_PX = "group-data-[collapsible=icon]:px-0";
const RAIL_ITEM = "group-data-[collapsible=icon]:flex group-data-[collapsible=icon]:justify-center";
// Mục đang chọn: nền xám nhạt (token --sidebar-primary), chữ đậm, icon cùng màu chữ; hover trên mục đang chọn giữ nguyên.
const ACTIVE = "data-active:bg-sidebar-primary data-active:font-semibold data-active:text-sidebar-primary-foreground hover:data-active:bg-sidebar-primary hover:data-active:text-sidebar-primary-foreground";

/** Nút Tài khoản ở đáy sidebar: avatar + tên (dòng trên) + vai trò (dòng dưới); mở menu Cài đặt / Đăng xuất. Thu gọn: chỉ còn avatar. */
function AccountMenu({ active, onNavigate }: { active: boolean; onNavigate: () => void }) {
  const { user, logout } = useAuth();
  if (!user) return null;
  const initials = user.username.replace(/[^a-z0-9]/gi, "").slice(0, 2).toUpperCase() || "?";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={`Tài khoản ${user.username}`}
        className={cn(
          "mt-2 flex h-12 w-full items-center gap-2.5 rounded-xl bg-background p-1.5 pr-3 text-left ring-1 ring-sidebar-border transition-colors outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring data-popup-open:bg-sidebar-accent",
          active && "bg-sidebar-primary hover:bg-sidebar-primary",
          "group-data-[collapsible=icon]:mx-auto group-data-[collapsible=icon]:size-10 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:p-0 group-data-[collapsible=icon]:ring-0",
        )}
      >
        <Avatar className="size-8 shrink-0">
          <AvatarFallback className="bg-primary/10 text-xs font-semibold text-primary">{initials}</AvatarFallback>
        </Avatar>
        <span className="flex min-w-0 flex-1 flex-col leading-tight group-data-[collapsible=icon]:hidden">
          <span className="truncate text-sm font-semibold text-sidebar-foreground">{accountName(user)}</span>
          <span className="truncate text-xs text-muted-foreground" title={ACCOUNT_ROLE_LABEL[user.role]}>
            {ACCOUNT_ROLE_LABEL[user.role]}
          </span>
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

/** Nút trong đầu sidebar. Desktop: thu gọn / mở rộng (sidebar-close); mobile: đóng menu trượt (align-justify, như nút mở). */
function CollapseButton() {
  const { isMobile, state, toggleSidebar } = useSidebar();
  const label = isMobile ? "Đóng menu" : state === "collapsed" ? "Mở rộng menu" : "Thu gọn menu";
  return (
    <Button variant="outline" size="icon-lg" className="shrink-0 text-muted-foreground" onClick={toggleSidebar} aria-label={label} title={label}>
      {isMobile ? <AlignJustifyIcon className="size-5" aria-hidden /> : <SidebarCloseIcon className="size-5" aria-hidden />}
    </Button>
  );
}

type Counts = { openIncidents: number | null; awaitingApproval: number | null };

const BADGE_CLASS: Record<NonNullable<NavItem["badge"]>, string> = {
  openIncidents: "bg-critical text-critical-foreground peer-hover/menu-button:text-critical-foreground peer-data-active/menu-button:text-critical-foreground",
  awaitingApproval: "bg-warning text-warning-foreground peer-hover/menu-button:text-warning-foreground peer-data-active/menu-button:text-warning-foreground",
};
const BADGE_LABEL: Record<NonNullable<NavItem["badge"]>, string> = {
  openIncidents: "incident đang mở",
  awaitingApproval: "incident chờ duyệt đề xuất",
};

/** Các nhóm menu. `search` null: chưa đọc được query (lúc prerender) → mục sáng theo đường dẫn. */
function NavGroups({ counts, search, onNavigate }: { counts: Counts; search: URLSearchParams | null; onNavigate: () => void }) {
  const pathname = usePathname();
  const navItem = (item: NavItem) => {
    const active = isNavActive(item.href, pathname, search);
    const count = item.badge ? counts[item.badge] : null;
    return (
      <SidebarMenuItem key={item.href} className={RAIL_ITEM}>
        <SidebarMenuButton
          isActive={active}
          tooltip={item.label}
          className={`${ITEM} ${ACTIVE}`}
          render={<Link href={item.href} aria-current={active ? "page" : undefined} onClick={onNavigate} />}
        >
          <item.icon />
          <span>{item.label}</span>
        </SidebarMenuButton>
        {count && item.badge ? (
          <SidebarMenuBadge className={cn("top-2! right-2.5 rounded-full px-1.5", BADGE_CLASS[item.badge])} aria-label={`${count} ${BADGE_LABEL[item.badge]}`}>
            {count}
          </SidebarMenuBadge>
        ) : null}
      </SidebarMenuItem>
    );
  };
  return NAV_GROUPS.map((group) => (
    <div key={group.label ?? "home"}>
      <SidebarGroup className={cn("px-3 py-1 group-data-[collapsible=icon]:py-0", RAIL_PX)}>
        {group.label ? (
          <SidebarGroupLabel className="px-3 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase group-data-[collapsible=icon]:hidden">
            {group.label}
          </SidebarGroupLabel>
        ) : null}
        <SidebarGroupContent>
          <SidebarMenu className="gap-1">{group.items.map(navItem)}</SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
    </div>
  ));
}

/** Đọc query để mục "Duyệt đề xuất" sáng đúng; useSearchParams cần Suspense (fallback: theo đường dẫn). */
function NavGroupsWithSearch(props: { counts: Counts; onNavigate: () => void }) {
  return <NavGroups {...props} search={useSearchParams()} />;
}

export function AppSidebar({ counts }: { counts: Counts }) {
  const { isMobile, setOpenMobile } = useSidebar();
  const pathname = usePathname();
  const { user } = useAuth();
  const closeMobile = () => isMobile && setOpenMobile(false);

  return (
    <Sidebar collapsible="icon">
      {/* Logo: biểu tượng (ảnh nền trong suốt) + chữ Nico (foreground) + Sight (xanh nhận diện), căn giữa theo chiều dọc với biểu tượng.
          Thu gọn: chỉ còn biểu tượng, nút mở rộng nằm ngay dưới. */}
      <SidebarHeader className="h-(--app-header-height) flex-row items-center justify-between px-4 group-data-[collapsible=icon]:h-auto group-data-[collapsible=icon]:flex-col group-data-[collapsible=icon]:gap-3 group-data-[collapsible=icon]:pr-0 group-data-[collapsible=icon]:pl-px group-data-[collapsible=icon]:py-3">
        <Link
          href="/dashboard"
          aria-label="NicoSight — Tổng quan"
          onClick={closeMobile}
          className="flex items-center gap-2.5 rounded-xl outline-none group-data-[collapsible=icon]:justify-center focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandMark priority className="size-[38px] shrink-0" />
          <span className="font-brand text-xl leading-none font-extrabold tracking-tight text-brand group-data-[collapsible=icon]:hidden">
            {/* "Nico" màu chữ chính, "Sight" xanh nhận diện. */}
            <span className="text-foreground">Nico</span>Sight
          </span>
        </Link>
        <CollapseButton />
      </SidebarHeader>

      {/* Menu chính — flex-1 nên đẩy nhóm cuối xuống sát đáy, để khoảng trống ở giữa */}
      {/* Mở rộng: giữa các nhóm không có đường kẻ, chỉ có nhãn nhóm.
          Thu gọn: nhãn nhóm ẩn, mọi icon cách đều nhau 4px, không có khoảng trống riêng giữa các nhóm. */}
      <SidebarContent className="gap-2 pt-2 group-data-[collapsible=icon]:gap-1 group-data-[collapsible=icon]:overflow-auto group-data-[collapsible=icon]:pt-4">
        <Suspense fallback={<NavGroups counts={counts} search={null} onNavigate={closeMobile} />}>
          <NavGroupsWithSearch counts={counts} onNavigate={closeMobile} />
        </Suspense>
      </SidebarContent>

      {/* Cuối sidebar: Có gì mới, Trợ giúp và menu Tài khoản (Cài đặt, Đăng xuất). Chaos chuyển lên nhóm Thử nghiệm (G5-36). */}
      <SidebarFooter className={cn("px-3 pt-3 pb-5", RAIL_PX)}>
        <SidebarMenu className="gap-1">
          <SidebarMenuItem className={RAIL_ITEM}>
            <ChangelogDrawer trigger={<SidebarMenuButton tooltip="Có gì mới" className={ITEM} />}>
              <HistoryIcon aria-hidden />
              <span>Có gì mới</span>
            </ChangelogDrawer>
          </SidebarMenuItem>
          <SidebarMenuItem className={RAIL_ITEM}>
            <SidebarMenuButton
              tooltip="Trợ giúp"
              className={ITEM}
              render={<a href={HELP_URL} target="_blank" rel="noopener noreferrer" onClick={closeMobile} />}
            >
              <CircleHelpIcon />
              <span>Trợ giúp</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
        {user ? <AccountMenu active={isNavActive(SETTINGS_NAV.href, pathname)} onNavigate={closeMobile} /> : null}
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
