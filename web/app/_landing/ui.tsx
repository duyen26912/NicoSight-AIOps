// Khối dùng chung của trang chào mừng. Trang có bảng màu riêng (xanh #2563EB, chữ #0F172A, viền #E2E8F0, nền tối
// #020617), không đổi theo màu chủ đạo / chế độ tối của dashboard.
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export const FOCUS = "outline-none focus-visible:ring-3 focus-visible:ring-[#3B82F6]/60";
const BTN = `inline-flex h-11 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold transition-[background-color,border-color,translate] duration-200 hover:-translate-y-0.5 motion-reduce:hover:translate-y-0 ${FOCUS}`;
export const BTN_PRIMARY = `${BTN} bg-[#2563EB] text-white hover:bg-[#1D4ED8]`;
export const BTN_OUTLINE = `${BTN} border border-[#CBD5E1] bg-white text-[#0F172A] hover:border-[#2563EB]`;
export const BTN_ON_DARK = `${BTN} border border-white/25 text-white hover:border-white/60`;

export function Section({ id, className, children }: { id: string; className?: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("scroll-mt-16 px-5 py-20 sm:px-8 lg:py-28", className)}>
      <div className="mx-auto w-full max-w-6xl">{children}</div>
    </section>
  );
}

export function Heading({ id, title, lead }: { id: string; title: string; lead?: string }) {
  return (
    <div data-reveal className="max-w-3xl">
      <h2 id={`${id}-title`} className="text-3xl leading-tight font-medium tracking-tight text-balance sm:text-5xl">
        {title}
      </h2>
      {lead ? <p className="mt-5 max-w-2xl text-base leading-7 text-[#475569] sm:text-lg sm:leading-8">{lead}</p> : null}
    </div>
  );
}
