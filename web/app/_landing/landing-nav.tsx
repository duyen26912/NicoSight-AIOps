"use client";

import { MenuIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { BrandMark } from "@/components/brand-logo";
import { cn } from "@/lib/utils";

import { NAV_LINKS } from "./content";
import { BTN_PRIMARY, FOCUS, GUTTER, NAV_CONTAINER } from "./ui";

/** Thanh điều hướng. "Đăng nhập" vào /login (đăng nhập nhanh demo nằm ở đó). */
export function LandingNav() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-[#E2E8F0] bg-white/90 backdrop-blur">
      <div className={GUTTER}>
        <div className={cn(NAV_CONTAINER, "flex h-16 items-center gap-4")}>
          <a href="#top" className={cn("flex items-center gap-2 rounded-lg", FOCUS)}>
            <BrandMark priority className="size-9" />
            <span className="font-brand text-xl font-extrabold tracking-tight">
              Nico <span className="text-[#2563EB]">Sight</span>
            </span>
          </a>
          <nav aria-label="Trang chào mừng" className="ml-6 hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((l) => (
              <a key={l.href} href={l.href} className={cn("rounded-lg px-3 py-2 text-sm font-medium text-[#475569] transition-colors hover:text-[#2563EB]", FOCUS)}>
                {l.label}
              </a>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Link href="/login" className={cn(BTN_PRIMARY, "h-10 px-5")}>
              Đăng nhập
            </Link>
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              aria-label={open ? "Đóng menu" : "Mở menu"}
              className={cn("grid size-10 place-items-center rounded-lg lg:hidden", FOCUS)}
            >
              {open ? <XIcon className="size-5" aria-hidden /> : <MenuIcon className="size-5" aria-hidden />}
            </button>
          </div>
        </div>
      </div>
      {open ? (
        <nav aria-label="Menu di động" className="border-t border-[#E2E8F0] px-5 py-3 lg:hidden">
          {NAV_LINKS.map((l) => (
            <a key={l.label} href={l.href} onClick={() => setOpen(false)} className={cn("block rounded-lg px-2 py-2.5 text-sm font-medium text-[#334155]", FOCUS)}>
              {l.label}
            </a>
          ))}
        </nav>
      ) : null}
    </header>
  );
}
