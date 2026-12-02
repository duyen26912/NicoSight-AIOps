"use client";

// Khung ứng dụng: Sidebar + top bar (breadcrumb, chuông thông báo). Tài khoản, Cài đặt, Đăng xuất nằm ở menu Tài khoản cuối sidebar.
// Số incident đang mở (badge sidebar) và thông báo của chuông dựng từ GET /incidents, poll thưa (15 s; 30 s khi
// có WebSocket). Nút Live / Pause (LiveToggle) điều khiển việc tự cập nhật của mọi màn (lib/live-updates.tsx).
// Trang /login không có khung. Chiều cao top bar = --app-header-height (globals.css) để trang con trừ ra khi cần
// vừa khít một màn hình (chi tiết incident).
import { AlignJustifyIcon, ChevronRightIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useIncidents } from "@/app/incidents/use-incidents";
import { isNavActive, NAV } from "@/components/app-nav";
import { AppSidebar } from "@/components/app-sidebar";
import { BrandMark } from "@/components/brand-logo";
import { isOpenIncident } from "@/components/incident-display";
import { LiveToggle } from "@/components/live-toggle";
import { NotificationsBell } from "@/components/notifications-bell";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { SidebarInset, SidebarProvider, useSidebar } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { LOGIN_PATH } from "@/lib/auth";
import { LiveUpdatesProvider } from "@/lib/live-updates";

function Breadcrumb({ pathname }: { pathname: string }) {
  const section = NAV.find((n) => isNavActive(n.href, pathname));
  const isDetail = section && section.href !== "/" && pathname !== section.href;
  return (
    <nav aria-label="Vị trí" className="flex min-w-0 items-center gap-1.5 text-sm">
      {section ? (
        isDetail ? (
          <Link href={section.href} className="text-muted-foreground transition-colors hover:text-foreground">
            {section.label}
          </Link>
        ) : (
          <span className="font-medium text-foreground">{section.label}</span>
        )
      ) : null}
      {isDetail ? (
        <>
          <ChevronRightIcon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
          <span className="truncate font-mono text-xs font-medium text-foreground">{decodeURIComponent(pathname.split("/").pop() ?? "")}</span>
        </>
      ) : null}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === LOGIN_PATH) return <>{children}</>;
  return (
    <LiveUpdatesProvider>
      <Chrome pathname={pathname}>{children}</Chrome>
    </LiveUpdatesProvider>
  );
}

/** Mobile: nút mở menu trượt từ trái. Desktop dùng nút thu gọn nằm trong sidebar nên ẩn nút này. */
function MobileMenuButton() {
  const { openMobile, toggleSidebar } = useSidebar();
  return (
    <Button variant="ghost" size="icon" className="-ml-2 size-10 md:hidden" onClick={toggleSidebar} aria-label="Mở menu" aria-expanded={openMobile}>
      <AlignJustifyIcon className="size-5" aria-hidden />
    </Button>
  );
}

/** Phần khung có sidebar (tách riêng để hook dữ liệu không chạy ở trang đăng nhập). */
function Chrome({ pathname, children }: { pathname: string; children: ReactNode }) {
  const { data } = useIncidents(15_000);
  const openIncidents = data ? data.filter(isOpenIncident).length : null;

  return (
    <TooltipProvider>
      <SidebarProvider>
        <AppSidebar openIncidents={openIncidents} />
        <SidebarInset className="min-w-0">
          <header className="sticky top-0 z-30 flex h-(--app-header-height) shrink-0 items-center gap-2 border-b bg-background/90 px-4 backdrop-blur supports-backdrop-filter:bg-background/75 md:px-6">
            <MobileMenuButton />
            <BrandMark className="size-7 md:hidden" />
            <Breadcrumb pathname={pathname} />
            <div className="ml-auto flex items-center gap-1.5">
              <LiveToggle />
              <ThemeToggle />
              <NotificationsBell incidents={data ?? null} />
            </div>
          </header>
          {children}
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  );
}
