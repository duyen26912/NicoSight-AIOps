// Khối dùng chung của trang chào mừng. Trang có bảng màu riêng (xanh #2563EB, chữ #0F172A, viền #E2E8F0, nền tối
// #020617), không đổi theo màu chủ đạo / chế độ tối của dashboard.
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** Lề ngang và khung nội dung dùng chung cho Navbar, Hero và các section để cùng một trục căn trái. */
export const GUTTER = "px-5 sm:px-8";
export const CONTAINER = "mx-auto w-full max-w-6xl";
/** Navbar và Hero: từ 1366px mép trái cách lề 150px (32px lề ngang + 118px). Mép phải của Navbar giữ theo
 * CONTAINER; Hero dịch cả khối (chữ lẫn cảnh server) sang trái thêm 20px nên bề rộng hai cột không đổi. */
const WIDE = "mx-auto w-full max-w-6xl min-[1366px]:ml-[118px] min-[1366px]:w-auto min-[1366px]:max-w-none";
export const NAV_CONTAINER = `${WIDE} min-[1366px]:mr-[max(0px,calc((100%-72rem)/2))]`;
export const HERO_CONTAINER = `${WIDE} min-[1366px]:mr-[calc(max(0px,(100%-72rem)/2)+20px)]`;
/** Tiêu đề chính của mọi section: Inter 500, 52px trên desktop (thu nhỏ trên màn hẹp), căn giữa. Nền tối thì đổi
 * màu ở section đó. */
export const SECTION_TITLE = "text-center font-sans text-[2rem] leading-[1.2] font-medium tracking-tight text-balance text-[#111827] sm:text-[2.5rem] lg:text-[3.25rem]";
/** Đoạn mô tả dưới tiêu đề section: 16/28 trên mobile, 18/32 từ 640px, căn giữa. */
export const SECTION_LEAD = "mx-auto text-center text-base leading-7 font-normal text-[#475569] sm:text-lg sm:leading-8";
export const FOCUS = "outline-none focus-visible:ring-3 focus-visible:ring-[#3B82F6]/60";
const BTN = `inline-flex h-11 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold transition-[background-color,border-color,translate] duration-200 hover:-translate-y-0.5 motion-reduce:hover:translate-y-0 ${FOCUS}`;
export const BTN_PRIMARY = `${BTN} bg-[#2563EB] text-white hover:bg-[#1D4ED8]`;
export const BTN_OUTLINE = `${BTN} border border-[#CBD5E1] bg-white text-[#0F172A] hover:border-[#2563EB]`;
export const BTN_ON_DARK = `${BTN} border border-white/25 text-white hover:border-white/60`;

export function Section({ id, className, containerClassName, children }: { id: string; className?: string; containerClassName?: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={cn("scroll-mt-16 py-20 lg:py-28", GUTTER, className)}>
      <div className={cn(CONTAINER, containerClassName)}>{children}</div>
    </section>
  );
}

export function Heading({ id, title, lead }: { id: string; title: string; lead?: string }) {
  return (
    <div data-reveal className="mx-auto max-w-5xl text-center">
      <h2 id={`${id}-title`} className={SECTION_TITLE}>
        {title}
      </h2>
      {lead ? <p className={cn(SECTION_LEAD, "mt-5 max-w-2xl text-balance")}>{lead}</p> : null}
    </div>
  );
}
