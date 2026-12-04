import type { Metadata } from "next";
import { Geist, Inter, Montserrat } from "next/font/google";
import Image from "next/image";
import { redirect } from "next/navigation";

import { BrandMark } from "@/components/brand-logo";
import { safeNext } from "@/lib/auth-paths";
import { hasValidSession } from "@/lib/session-server";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Đăng nhập - ITOPS-03" };

// Font riêng của trang đăng nhập: tiêu đề lớn NicoSight dùng Montserrat; logo góc trên dùng Geist (như sidebar), thẻ đăng nhập dùng Inter.
// Các màn trong dashboard giữ font chung ở app/layout.tsx.
const inter = Inter({ subsets: ["latin", "vietnamese"] });
const montserrat = Montserrat({ subsets: ["latin", "vietnamese"] });
const geist = Geist({ subsets: ["latin"] });

/** Chữ "NicoSight" hai màu (navy + xanh) dùng cho logo góc trên và tiêu đề lớn. */
function Wordmark() {
  return (
    <>
      <span className="text-[#10264A]">Nico</span>
      <span className="text-[#3B82F6]">Sight</span>
    </>
  );
}

// Trang đăng nhập luôn dùng giao diện sáng (không theo ThemeToggle): theme-light giữ token sáng, vẫn theo màu chủ đạo.
export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next } = await searchParams;
  // G5-36: đã đăng nhập thì redirect ngay phía server, không render form rồi mới chuyển trang ở client (nháy).
  if (await hasValidSession()) redirect(safeNext(typeof next === "string" ? next : undefined));
  return (
    <main className={`${montserrat.className} theme-light relative isolate flex flex-1 flex-col overflow-hidden bg-[#E4EEFF] text-[#111827] scheme-light`}>
      <Image src="/brand/login-background.webp" alt="" fill loading="eager" unoptimized className="-z-10 object-cover" />

      <header className="flex items-center gap-1.5 px-4 pt-4 sm:px-8 sm:pt-5">
        {/* File mark có viền sáng trong suốt quanh ô vuông nên đặt size lớn hơn phần nhìn thấy. */}
        <BrandMark priority className="size-[52px]" />
        <span aria-hidden className={`${geist.className} text-[26px] leading-none font-extrabold`}>
          <Wordmark />
        </span>
      </header>

      <div className="grid flex-1 items-center gap-8 px-4 py-4 sm:px-8 lg:grid-cols-[55fr_45fr] lg:pb-[clamp(1rem,calc(100dvh-44rem),4rem)]">
        <div aria-hidden className="hidden justify-center lg:flex">
          <div className="relative -translate-y-[15px] pl-12 [@media(max-height:700px)]:-translate-y-[31px]">
            <span className="absolute top-[36%] left-0 size-3.5 rounded-full bg-[#7CC0FB] opacity-50 blur-[1px]" />
            <span className="absolute top-[66%] left-5 size-3.5 rounded-full bg-[#7CC0FB] opacity-50 blur-[1px]" />
            <div className="flex items-center gap-5 text-xl font-medium tracking-[0.2em] text-[#8B95A9]">
              THE
              <span className="h-px w-40 bg-linear-to-r from-[#AAB4C8] to-transparent" />
            </div>
            <p className="mt-2 text-[64px] leading-[1.2] font-extrabold xl:text-[80px]">
              <Wordmark />
            </p>
            <p className="mt-1 text-xl font-medium tracking-[0.28em] text-[#8B95A9]">FUTURE</p>
          </div>
        </div>

        <div className="flex justify-center">
          {/* pb-10 < pt-16 (G5-36): tiêu đề trong form kéo lên 25px, nên đáy cần ít lề hơn để khoảng trống trên / dưới
              trông bằng nhau. */}
          <div
            className={`${inter.className} @container flex min-h-[540px] w-full max-w-[470px] items-center justify-center rounded-3xl bg-white/85 px-5 pt-16 pb-10 shadow-[0_18px_50px_-20px_rgb(16_38_74/0.25)] backdrop-blur-sm lg:-translate-x-10 lg:-translate-y-4`}
          >
            <LoginForm next={typeof next === "string" ? next : undefined} />
          </div>
        </div>
      </div>
    </main>
  );
}
