"use client";

// Khung ứng dụng: Sidebar + top bar (tìm kiếm toàn hệ thống, chuông thông báo). Tài khoản, Cài đặt, Đăng xuất nằm ở menu Tài khoản cuối sidebar.
// Số incident đang mở (badge sidebar) và thông báo của chuông dựng từ GET /incidents, poll thưa (15 s; 30 s khi
// có WebSocket). Nút Live / Pause (LiveToggle) điều khiển việc tự cập nhật của mọi màn (lib/live-updates.tsx).
// Trang chào mừng "/" và /login không có khung. Chiều cao top bar = --app-header-height (globals.css) để trang con trừ ra khi cần
// vừa khít một màn hình (chi tiết incident).
import { AlignJustifyIcon } from "lucide-react";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useIncidents } from "@/app/incidents/use-incidents";
import { AppSidebar } from "@/components/app-sidebar";
import { BrandMark } from "@/components/brand-logo";
import { ChatRobot } from "@/components/chat-robot/chat-robot";
import { showChatRobot } from "@/components/chat-robot/visibility";
import { CommandPalette } from "@/components/command-palette";
import { isOpenIncident } from "@/components/incident-display";
import { LiveToggle } from "@/components/live-toggle";
import { ProductTourProvider } from "@/components/product-tour";
import { NotificationsBell } from "@/components/notifications-bell";
import { ShopLink } from "@/components/shop-link";
import { ThemeToggle } from "@/components/theme-toggle";
import { TourButton } from "@/components/tour-button";
import { Button } from "@/components/ui/button";
import { SidebarInset, SidebarProvider, useSidebar } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { LOGIN_PATH, WELCOME_PATH } from "@/lib/auth";
import { LiveUpdatesProvider } from "@/lib/live-updates";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === LOGIN_PATH || pathname === WELCOME_PATH) return <>{children}</>;
  return (
    <LiveUpdatesProvider>
      <Chrome>{children}</Chrome>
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
function Chrome({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const hasChatRobot = showChatRobot(pathname);
  const { data } = useIncidents(15_000);
  const counts = {
    openIncidents: data ? data.filter(isOpenIncident).length : null,
    awaitingApproval: data ? data.filter((i) => i.status === "awaiting_approval").length : null,
  };

  return (
    <TooltipProvider>
      <SidebarProvider>
        <ProductTourProvider>
          <AppSidebar counts={counts} />
          {/* Chừa khoảng trống dưới khi có robot AI nổi ở góc dưới phải để không che nút phân trang / thao tác cuối trang. */}
          <SidebarInset className={cn("min-w-0", hasChatRobot && "pb-24")}>
            <header className="sticky top-0 z-30 flex h-(--app-header-height) shrink-0 items-center gap-2 border-b bg-card px-4 md:px-6 [&_button:hover]:text-primary">
              <MobileMenuButton />
              <BrandMark className="size-7 md:hidden" />
              <CommandPalette incidents={data ?? null} />
              <div className="ml-auto flex items-center gap-1.5">
                <LiveToggle />
                <ShopLink />
                <TourButton />
                <ThemeToggle />
                <NotificationsBell incidents={data ?? null} />
              </div>
            </header>
            {children}
          </SidebarInset>
          <ChatRobot />
        </ProductTourProvider>
      </SidebarProvider>
    </TooltipProvider>
  );
}
