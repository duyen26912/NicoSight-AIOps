"use client";

// Header chung: menu + user / vai trò đang đăng nhập + đăng xuất (MVP-05). MVP-11 mở rộng layout từ đây.
import { LogOutIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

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
import { Skeleton } from "@/components/ui/skeleton";
import { LOGIN_PATH, ROLE_LABEL, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Tổng quan" },
  { href: "/incidents", label: "Incidents" },
  { href: "/chaos", label: "Chaos" },
  { href: "/audit", label: "Audit" },
];

function initials(name: string): string {
  return name.replace(/[^a-z0-9]/gi, "").slice(0, 2).toUpperCase() || "?";
}

export function AppHeader() {
  const pathname = usePathname();
  const { user, loading, logout } = useAuth();
  if (pathname === LOGIN_PATH) return null;

  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-backdrop-filter:bg-background/80">
      <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-4 px-4">
        <Link href="/" className="shrink-0 font-semibold tracking-tight">
          ITOPS-03
        </Link>
        <nav className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
          {NAV.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  buttonVariants({ variant: "ghost", size: "sm" }),
                  active ? "bg-muted text-foreground" : "text-muted-foreground",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        {loading ? (
          <Skeleton className="h-8 w-32" />
        ) : user ? (
          <DropdownMenu>
            <DropdownMenuTrigger
              className={cn(buttonVariants({ variant: "ghost" }), "h-9 gap-2 px-1.5")}
              aria-label={`Tài khoản ${user.username}`}
            >
              <Avatar size="sm">
                <AvatarFallback>{initials(user.username)}</AvatarFallback>
              </Avatar>
              <span className="hidden text-sm font-medium sm:inline">{user.display_name || user.username}</span>
              <Badge variant={user.role === "lead" ? "default" : "secondary"}>{ROLE_LABEL[user.role]}</Badge>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52">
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
        ) : null}
      </div>
    </header>
  );
}
