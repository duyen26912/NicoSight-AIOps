// Các section tĩnh của trang chào mừng.
import { ArrowRightIcon, BookOpenIcon, MousePointerClickIcon, PlayIcon, ShieldCheckIcon, SparkleIcon } from "lucide-react";
import Link from "next/link";

import { BrandMark } from "@/components/brand-logo";
import { cn } from "@/lib/utils";

import { ACCOUNTS, AGENTS, CAPABILITIES, FEATURES, GUIDE_STEPS, NAV_LINKS, REPO_URL, SAFETY_RESULT, TEAM, TRUST } from "./content";
import { ServerScene } from "./server-scene";
import { BTN_ON_DARK, BTN_PRIMARY, FOCUS, GUTTER, Heading, Section, HERO_CONTAINER, SECTION_LEAD, SECTION_TITLE } from "./ui";

export function Hero() {
  return (
    <section aria-labelledby="hero-title" className={cn("bg-[#020617] bg-[radial-gradient(60%_70%_at_75%_30%,rgb(37_99_235/0.22),transparent)] flex min-h-[calc(100svh-65px)] flex-col justify-center overflow-hidden py-8 text-white", GUTTER)}>
      <div className={cn(HERO_CONTAINER, "grid items-center gap-10 lg:grid-cols-[1.2fr_1fr] lg:gap-6 min-[1366px]:grid-cols-[minmax(0,1fr)_30rem] 2xl:grid-cols-[minmax(0,1fr)_32rem]")}>
        <div data-reveal>
          <p className="text-base leading-7 font-bold text-[#93C5FD] sm:text-lg sm:leading-8">ITOPS3 · SRE AGENT</p>
          <h1 id="hero-title" className="mt-4 text-4xl leading-[1.12] font-bold tracking-tight text-balance sm:text-5xl lg:text-[3.25rem] xl:text-[3.75rem] 2xl:text-[4rem]">
            Giám sát hệ thống và phát hiện sự cố thông minh bằng AI
          </h1>
          <p className="mt-6 max-w-xl text-base leading-7 text-[#CBD5E1] sm:text-lg sm:leading-8">
            NicoSight giúp bạn theo dõi hệ thống, nhanh chóng phát hiện sự cố, tìm ra nguyên nhân và đưa ra hướng khắc
            phục phù hợp.
            <span className="block">Mọi thay đổi đều cần được con người xem xét và phê duyệt trước khi thực hiện.</span>
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href="#watch" className={BTN_PRIMARY}>
              <PlayIcon className="size-4" aria-hidden />
              Xem demo
            </a>
            <Link href="/login" className={BTN_ON_DARK}>
              Đăng nhập
            </Link>
          </div>
          <a href="#start" className={cn("mt-6 inline-flex items-center gap-1.5 rounded text-sm text-[#93C5FD] hover:text-white", FOCUS)}>
            Lần đầu sử dụng? Xem hướng dẫn bắt đầu
            <ArrowRightIcon className="size-4" aria-hidden />
          </a>
        </div>
        <ServerScene className="h-80 min-w-0 sm:h-[28rem] lg:-mr-8 lg:h-[min(36rem,calc(100svh-65px-4rem))] xl:-mr-12 2xl:-mr-40" />
      </div>
    </section>
  );
}

/** Tổng quan dạng sơ đồ nhánh: nút NicoSight ở trái toả ra từng năng lực, mỗi năng lực kèm việc làm và đầu ra. */
export function Overview() {
  return (
    <Section id="overview" containerClassName="max-w-[80rem]" className="flex min-h-[calc(100svh-65px)] flex-col justify-center overflow-hidden bg-[#F5F9FF] bg-[radial-gradient(35%_45%_at_10%_30%,rgb(37_99_235/0.12),transparent),radial-gradient(35%_45%_at_95%_90%,rgb(37_99_235/0.09),transparent)] py-14 lg:py-6">
      <div data-reveal className="mx-auto max-w-5xl text-center">
        <h2 id="overview-title" className={SECTION_TITLE}>
          Tổng quan nền tảng
        </h2>
        <p className={cn(SECTION_LEAD, "mt-3 text-balance")}>
          <span className="block">Một service lỗi kéo theo nhiều service khác và monitoring phát hàng chục alert cùng lúc.</span>
          <span className="block">NicoSight gom tín hiệu, tìm service gốc và trình bày bằng chứng để SRE và Team Lead quyết định.</span>
        </p>
      </div>

      <div data-reveal className="mt-10 lg:mt-8 xl:mx-auto xl:w-fit">
        <div className="flex flex-col items-center gap-8 lg:flex-row lg:gap-0">
          <div role="img" aria-label="NicoSight" className="grid size-40 shrink-0 place-content-center rounded-full border-2 border-[#60A5FA] bg-white text-center shadow-[0_0_36px_-4px_rgb(37_99_235/0.45)]">
            <span aria-hidden className="text-2xl leading-none font-black tracking-tighter">
              N
              <span className="relative -mr-[0.05em] inline-block tracking-normal text-[#2563EB]">
                ı
                <SparkleIcon className="absolute top-[-0.01em] left-1/2 size-[0.3em] -translate-x-1/2 fill-[#2563EB]" />
              </span>
              coSight
            </span>
          </div>
          <span aria-hidden className="hidden h-px w-14 shrink-0 bg-[#93C5FD] lg:block" />

          <ul className="grid w-full flex-1 auto-rows-fr xl:w-auto xl:flex-none">
            {CAPABILITIES.map(({ icon: Icon, name, does, output }, i) => (
              <li key={name} className="relative flex py-2 lg:py-1.5 lg:pl-8">
                {/* Trục dọc nối các nhánh: nhánh đầu và cuối chỉ vẽ nửa phía trong. */}
                <span aria-hidden className={cn("absolute left-0 hidden w-px bg-[#93C5FD] lg:block", i === 0 ? "top-1/2 bottom-0" : i === CAPABILITIES.length - 1 ? "top-0 bottom-1/2" : "inset-y-0")} />
                <span aria-hidden className="absolute top-1/2 left-0 hidden h-px w-8 bg-[#93C5FD] lg:block" />
                <div className="flex w-full flex-col items-stretch lg:flex-row">
                  <h3 className="flex shrink-0 items-center gap-4 rounded-2xl bg-[#1D4ED8] px-6 py-3.5 text-base leading-snug font-bold text-white shadow-[0_14px_28px_-16px_rgb(29_78_216/0.7)] lg:w-72 xl:w-[23rem] xl:whitespace-nowrap">
                    <Icon className="size-8 shrink-0 text-[#BFDBFE]" aria-hidden />
                    {name}
                  </h3>
                  <span aria-hidden className="hidden h-px w-8 shrink-0 self-center bg-[#93C5FD] lg:block" />
                  <div className="mt-2 flex flex-1 flex-col justify-center rounded-2xl border border-[#BFDBFE] bg-[#DBEAFE] px-5 py-3 lg:mt-0 lg:py-2.5">
                    <p className="text-sm leading-6 text-[#0F172A] xl:whitespace-nowrap">{does}</p>
                    <p className="text-sm leading-6 font-semibold text-[#1D4ED8]">{output}</p>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}

export function Features() {
  return (
    <Section id="features">
      <Heading id="features" title="Tính năng chính" />
      <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((f) => (
          <div key={f.title} data-reveal className="rounded-2xl border border-[#E2E8F0] p-6 transition-[border-color,box-shadow] hover:border-[#93C5FD] hover:shadow-lg hover:shadow-blue-900/5">
            <f.icon className="size-6 text-[#2563EB]" aria-hidden />
            <h3 className="mt-4 text-base leading-snug font-bold text-black">{f.title}</h3>
            <p className="mt-2 text-sm leading-6 font-normal text-[#0F172A]">{f.text}</p>
          </div>
        ))}
      </div>
    </Section>
  );
}

export function Architecture() {
  return (
    <Section id="architecture">
      <Heading id="architecture" title="Kiến trúc Agent" lead="Một đội ngũ chuyên trách, một bộ điều phối duy nhất." />
      <div data-reveal className="mx-auto mt-12 max-w-sm rounded-2xl bg-[#020617] p-6 text-center text-white">
        <h3 className="text-lg font-semibold">NicoSight SRE Agent</h3>
        <p className="mt-2 text-sm leading-6 text-[#CBD5E1]">Điều phối điều tra RCA, tổng hợp bằng chứng và soạn đề xuất khắc phục.</p>
      </div>
      <div aria-hidden className="mx-auto h-8 w-px bg-[#93C5FD]" />
      <div aria-hidden className="mx-auto hidden h-px w-2/3 bg-[#93C5FD] md:block" />
      <div className="grid gap-5 md:grid-cols-3">
        {AGENTS.map((a) => (
          <div key={a.name} className="flex flex-col items-center">
            <div aria-hidden className="hidden h-8 w-px bg-[#93C5FD] md:block" />
            <div data-reveal className="h-full w-full rounded-2xl border border-[#E2E8F0] p-6">
              <a.icon className="size-6 text-[#2563EB]" aria-hidden />
              <h3 className="mt-3 font-semibold">{a.name}</h3>
              <p className="mt-1 text-sm text-[#64748B]">{a.role}</p>
              <ul className="mt-4 space-y-2 text-sm leading-6 text-[#334155]">
                {a.items.map((item) => (
                  <li key={item} className="flex gap-2">
                    <span aria-hidden className="mt-2.5 size-1.5 shrink-0 rounded-full bg-[#3B82F6]" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </div>
    </Section>
  );
}

export function GettingStarted() {
  return (
    <Section id="start">
      <Heading id="start" title="Hướng dẫn bắt đầu" lead="Chọn vai để đăng nhập, rồi đi theo luồng xử lý một sự cố từ đầu đến cuối." />
      <div className="mt-12 grid gap-10 lg:grid-cols-[1fr_1.1fr]">
        <div data-reveal className="space-y-4">
          {ACCOUNTS.map((a) => (
            <div key={a.username} className="rounded-2xl border border-[#E2E8F0] p-5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-semibold">{a.username}</span>
                <span className="rounded-md bg-[#EFF6FF] px-2 py-0.5 text-xs font-semibold text-[#1D4ED8]">{a.role}</span>
                <span className="text-sm text-[#64748B]">{a.title}</span>
              </div>
              <p className="mt-2 text-sm leading-6 text-[#475569]">{a.can}</p>
            </div>
          ))}
          <p className="text-sm leading-6 text-[#64748B]">Incident Commander là vai nhận theo từng incident. Khi chế độ demo tắt, đăng nhập bằng mật khẩu.</p>
        </div>
        <div data-reveal>
          <ol className="space-y-5">
            {GUIDE_STEPS.map((text, i) => (
              <li key={text} className="flex gap-4">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-[#EFF6FF] text-sm font-semibold text-[#1D4ED8]">{i + 1}</span>
                <p className="pt-1 leading-6 text-[#334155]">{text}</p>
              </li>
            ))}
          </ol>
          <Link href="/login" className={cn(BTN_PRIMARY, "mt-8")}>
            Bắt đầu đăng nhập
            <ArrowRightIcon className="size-4" aria-hidden />
          </Link>
        </div>
      </div>
    </Section>
  );
}

export function Trust() {
  return (
    <Section id="trust" className="bg-[#F8FAFC]">
      <Heading
        id="trust"
        title="Tự động đủ để tin: NicoSight điều tra, bạn quyết định"
        lead="Agent cần rào chắn. NicoSight làm việc trong lớp kiểm soát viết bằng code: quyền theo vai trò, phê duyệt của con người và kiểm thử an toàn."
      />
      <div className="mt-16 grid gap-10 md:grid-cols-3 md:gap-0">
        {TRUST.map((t) => (
          <div key={t.title} data-reveal className="border-l border-[#CBD5E1] pr-6 pl-7">
            <h3 className="text-xl leading-snug font-semibold">{t.title}</h3>
            <p className="mt-4 leading-7 text-[#475569]">{t.text}</p>
          </div>
        ))}
      </div>
      <p data-reveal className="mt-16 max-w-3xl text-lg leading-8 text-[#334155]">{SAFETY_RESULT}</p>
    </Section>
  );
}

const START_CARDS = [
  { tag: "Hướng dẫn", icon: BookOpenIcon, question: "Tôi bắt đầu từ đâu?", title: "Chọn đúng vai và đi theo 6 thao tác", text: "Tài khoản nào làm được gì, và luồng demo từ tạo sự cố đến xem Nhật ký audit.", href: "#start" },
  { tag: "Kiểm soát", icon: ShieldCheckIcon, question: "Có đáng tin không?", title: "AI bị giới hạn ở đâu", text: "Tool chỉ đọc, phê duyệt của con người, SoD và kết quả safety gate.", href: "#trust" },
  { tag: "Xem thử", icon: PlayIcon, question: "Xem nó làm việc được không?", title: "Mô phỏng sự cố paymentservice rò rỉ bộ nhớ", text: "Từ alert đến root cause, bằng chứng, đề xuất và phê duyệt.", href: "#demo" },
  { tag: "Tự trải nghiệm", icon: MousePointerClickIcon, question: "Tôi tự thử được không?", title: "Vào platform bằng tài khoản demo", text: "Đăng nhập, tạo sự cố thử nghiệm và xử lý trên trang Tổng quan.", href: "/login" },
];

export function StartHere() {
  return (
    <Section id="explore" className="bg-[#F8FAFC]">
      <Heading id="explore" title="Đang tìm hiểu AI SRE? Bắt đầu ở đây." lead="Chọn câu hỏi bạn đang quan tâm, rồi xem NicoSight làm việc và tự tay thử." />
      <div className="mt-12 grid gap-5 md:grid-cols-2">
        {START_CARDS.map((c) => (
          <Link
            key={c.title}
            href={c.href}
            data-reveal
            className={cn("group rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-sm transition-[border-color,box-shadow] hover:border-[#93C5FD] hover:shadow-lg hover:shadow-blue-900/5", FOCUS)}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-md bg-[#EFF6FF] px-2.5 py-1 text-xs font-bold tracking-wide text-[#1D4ED8] uppercase">
                <c.icon className="size-3.5" aria-hidden />
                {c.tag}
              </span>
              <span className="text-sm text-[#64748B]">{c.question}</span>
            </div>
            <h3 className="mt-6 text-lg font-semibold group-hover:text-[#1D4ED8]">{c.title}</h3>
            <p className="mt-2 leading-7 text-[#475569]">{c.text}</p>
          </Link>
        ))}
      </div>
    </Section>
  );
}

export function LandingFooter() {
  const link = cn("rounded text-sm text-[#CBD5E1] hover:text-white", FOCUS);
  return (
    <footer className="bg-[#020617] px-5 py-16 text-white sm:px-8">
      <div className="mx-auto max-w-6xl">
        <div className="grid gap-10 md:grid-cols-[2fr_1fr_1fr]">
          <div>
            <div className="flex items-center gap-2">
              <BrandMark className="size-9" />
              <span className="font-brand text-xl font-extrabold">Nico Sight</span>
            </div>
            <p className="mt-4 max-w-sm text-sm leading-6 text-[#94A3B8]">
              ITOPS-03: AI Agent giám sát hạ tầng và chẩn đoán sự cố. Nhóm NicoSight, AI20K Build Phase Cohort 5.
            </p>
          </div>
          <nav aria-label="Trong trang" className="flex flex-col items-start gap-2.5">
            <h2 className="mb-1 text-sm font-semibold">Sản phẩm</h2>
            {NAV_LINKS.map((l) => (
              <a key={l.href} href={l.href} className={link}>{l.label}</a>
            ))}
          </nav>
          <nav aria-label="Liên kết" className="flex flex-col items-start gap-2.5">
            <h2 className="mb-1 text-sm font-semibold">Liên kết</h2>
            <Link href="/login" className={link}>Đăng nhập</Link>
            <a href="#start" className={link}>Hướng dẫn bắt đầu</a>
            <a href={REPO_URL} target="_blank" rel="noreferrer" className={link}>GitHub (repo riêng tư)</a>
          </nav>
        </div>

        <h2 className="mt-14 text-sm font-semibold">Nhóm phát triển</h2>
        <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {TEAM.map((m) => (
            <li key={m.studentId} className="rounded-xl border border-white/10 bg-white/5 p-4">
              <p className="font-semibold">{m.name}</p>
              <p className="mt-1 text-sm text-[#93C5FD]">{m.role}</p>
              <p className="mt-3 text-xs text-[#94A3B8]">
                MSSV <span className="font-mono text-[#CBD5E1]">{m.studentId}</span>
              </p>
            </li>
          ))}
        </ul>
      </div>
    </footer>
  );
}
