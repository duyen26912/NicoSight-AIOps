"use client";

// Khung ứng dụng: Sidebar + top bar (breadcrumb, tài khoản / vai trò, đăng xuất — MVP-05) + nội dung.
// Trang /login không có khung. Chiều cao top bar = --app-header-height (globals.css) để trang con trừ ra khi cần
// vừa khít một màn hình (chi tiết incident).
import { ChevronRightIcon, LogOutIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { isNavActive, NAV } from "@/components/app-nav";
import { BrandMark } from "@/components/brand-logo";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { Skeleton } from "@/components/ui/skeleton";
import { TooltipProvider } from "@/components/ui/tooltip";
import { LOGIN_PATH, ROLE_LABEL, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

function initials(name: string): string {
  return name.replace(/[^a-z0-9]/gi, "").slice(0, 2).toUpperCase() || "?";
}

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

function UserMenu() {
  const { user, loading, logout } = useAuth();
  if (loading) return <Skeleton className="h-8 w-36" />;
  if (!user) return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className={cn(buttonVariants({ variant: "ghost" }), "h-10 gap-2.5 px-1.5")}
        aria-label={`Tài khoản ${user.username}`}
      >
        <Avatar>
          <AvatarFallback className="bg-primary/10 font-semibold text-primary">{initials(user.username)}</AvatarFallback>
        </Avatar>
        <span className="hidden flex-col items-start leading-tight sm:flex">
          <span className="text-sm font-medium text-foreground">{user.display_name || user.username}</span>
          <span className="text-xs text-muted-foreground">{ROLE_LABEL[user.role]}</span>
        </span>
        <Badge variant={user.role === "lead" ? "default" : "secondary"} className="sm:hidden">
          {ROLE_LABEL[user.role]}
        </Badge>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel>
            Đăng nhập: <span className="font-mono text-foreground">{user.username}</span>
            <br />
            Vai trò: <span className="text-foreground">{ROLE_LABEL[user.role]}</span>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onClick={() => void logout()}>
          <LogOutIcon />
          Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === LOGIN_PATH) return <>{children}</>;

  return (
    <TooltipProvider>
      <SidebarProvider>
        <AppSidebar />
        <SidebarInset className="min-w-0">
          <header className="sticky top-0 z-30 flex h-(--app-header-height) shrink-0 items-center gap-2 border-b bg-background/90 px-4 backdrop-blur supports-backdrop-filter:bg-background/75 md:px-6">
            <SidebarTrigger className="-ml-1.5" />
            <BrandMark className="size-7 md:hidden" />
            <Separator orientation="vertical" className="mx-1 hidden h-5 data-vertical:self-center md:block" />
            <Breadcrumb pathname={pathname} />
            <div className="ml-auto flex items-center gap-2">
              <UserMenu />
            </div>
          </header>
          {children}
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  );
}
