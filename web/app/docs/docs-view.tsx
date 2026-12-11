"use client";

// Trang Tài liệu (G7-06): mục lục 10 chương bên trái, nội dung chương ở giữa, "Trong chương này" + mẹo bên phải.
// Chương đang mở nằm trên URL (?c=02) để gửi link được; mục bên phải sáng theo phần đang cuộn tới.
// Mở trang thì sidebar chính tự thu gọn (desktop) để đủ chỗ cho 3 cột; rời trang thì mở lại nếu trước đó đang mở.
import { ArrowLeftIcon, ArrowRightIcon, ArrowUpIcon, CompassIcon, FileTextIcon } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useEffectEvent, useState } from "react";

import { useSidebar } from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";

import { CHAPTERS } from "./chapters";
import { chapterHref, neighbours, resolveChapterId } from "./docs-nav";

const IDS = CHAPTERS.map((c) => c.id);
const REPO_BLOB = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060/blob/develop/";
// Cột phải dính dưới top bar (mục lục trái cũng dính nhưng không giới hạn chiều cao, để luôn hiện đủ 10 chương).
const STICKY = "lg:sticky lg:top-[calc(var(--app-header-height)+1.5rem)] lg:max-h-[calc(100vh-var(--app-header-height)-3rem)]";

/** Mục đang đọc: phần cuối cùng đã cuộn qua mép trên (dưới top bar). */
function useActiveSection(ids: string[]): string | null {
  const [active, setActive] = useState<string | null>(ids[0] ?? null);
  useEffect(() => {
    const onScroll = () => {
      const top = 140;
      let current = ids[0] ?? null;
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= top) current = id;
      }
      // Cuộn chạm đáy: mục cuối sáng dù tiêu đề chưa lên tới mép trên.
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) current = ids.at(-1) ?? current;
      setActive(current);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [ids]);
  return active;
}

/** Thu gọn sidebar chính khi vào trang; rời trang thì trả lại trạng thái mở nếu chính trang này đã thu gọn. */
function useCollapseSidebar(): void {
  const { open, setOpen, isMobile } = useSidebar();
  // Trạng thái lúc vừa vào trang (giữ nguyên qua các lần render sau).
  const [wasOpen] = useState(open);
  // setOpen của SidebarProvider đổi mỗi khi `open` đổi: gọi qua effect event để effect không chạy lại (thu gọn → mở lại → …).
  const apply = useEffectEvent((value: boolean) => setOpen(value));
  useEffect(() => {
    if (isMobile || !wasOpen) return;
    apply(false);
    return () => apply(true);
  }, [isMobile, wasOpen]);
}

export function DocsView() {
  useCollapseSidebar();
  const router = useRouter();
  const chapterId = resolveChapterId(useSearchParams().get("c"), IDS);
  const chapter = CHAPTERS.find((c) => c.id === chapterId) ?? CHAPTERS[0];
  const { prev, next } = neighbours(chapter.id, IDS);
  const sectionIds = chapter.sections.map((s) => s.id);
  const active = useActiveSection(sectionIds);

  // Đổi chương: về đầu trang.
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [chapterId]);

  const goTo = (id: string) => router.push(chapterHref(id), { scroll: false });
  const scrollToSection = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
    history.replaceState(null, "", `${chapterHref(chapter.id)}#${id}`);
  };

  return (
    <main className="flex-1 p-4 md:p-6 lg:p-8">
      <div className="mx-auto grid max-w-[1600px] gap-6 lg:grid-cols-[340px_minmax(0,1fr)] xl:grid-cols-[340px_minmax(0,1fr)_260px] xl:gap-10">
        {/* Mục lục: màn hẹp là ô chọn, từ lg là cột dính bên trái. */}
        <div className="lg:hidden">
          <label htmlFor="docs-chapter" className="mb-1.5 block text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Mục lục {CHAPTERS.length} chương
          </label>
          <select
            id="docs-chapter"
            value={chapter.id}
            onChange={(e) => goTo(e.target.value)}
            className="h-10 w-full rounded-lg border bg-card px-3 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {CHAPTERS.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id}. {c.title}
              </option>
            ))}
          </select>
        </div>
        <nav aria-label="Mục lục tài liệu" className="hidden h-fit flex-col rounded-2xl border bg-card lg:sticky lg:top-[calc(var(--app-header-height)+1.5rem)] lg:flex">
          <p className="px-6 pt-5 pb-3 text-sm font-semibold tracking-wider text-muted-foreground uppercase">Mục lục {CHAPTERS.length} chương</p>
          <ol className="space-y-0.5 px-3 pb-4">
            {CHAPTERS.map((c) => {
              const current = c.id === chapter.id;
              return (
                <li key={c.id}>
                  <Link
                    href={chapterHref(c.id)}
                    scroll={false}
                    aria-current={current ? "page" : undefined}
                    className={cn(
                      "flex gap-3 rounded-lg px-3 py-1.5 text-sm leading-6 text-foreground/80 transition-colors hover:bg-muted hover:text-foreground",
                      current && "bg-muted font-medium text-foreground",
                    )}
                  >
                    <span className="mt-px font-mono text-sm text-muted-foreground">{c.id}</span>
                    <span>{c.title}</span>
                  </Link>
                </li>
              );
            })}
          </ol>
        </nav>

        {/* Nội dung chương */}
        <article className="min-w-0 border-t pt-8 lg:pt-10">
          <header className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="rounded-md bg-muted px-2.5 py-1 font-mono text-sm text-foreground">Chương {chapter.id}</span>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground md:text-3xl">{chapter.title}</h1>
          </header>
          <div className="mt-5">{chapter.intro}</div>

          <div className="mt-8 space-y-10">
            {chapter.sections.map((s) => (
              <section key={s.id} id={s.id} className="scroll-mt-[calc(var(--app-header-height)+1.5rem)] space-y-4" aria-labelledby={`${s.id}-title`}>
                <h2 id={`${s.id}-title`} className="text-xl font-semibold tracking-tight text-foreground">
                  {s.title}
                </h2>
                {s.body}
              </section>
            ))}
          </div>

          <div className="mt-10 rounded-xl border bg-card p-4">
            <p className="text-sm font-medium text-foreground">Tài liệu gốc</p>
            <ul className="mt-2 flex flex-wrap gap-2">
              {chapter.sources.map((src) => (
                <li key={src}>
                  <a
                    href={`${REPO_BLOB}${src}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-md border bg-muted/50 px-2 py-1 font-mono text-xs text-foreground/80 hover:bg-muted hover:text-foreground"
                  >
                    <FileTextIcon className="size-3.5" aria-hidden />
                    {src}
                  </a>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            {prev ? <PagerLink id={prev} dir="prev" /> : <span className="hidden sm:block" />}
            {next ? <PagerLink id={next} dir="next" /> : null}
          </div>
        </article>

        {/* Trong chương này */}
        <aside className={cn("hidden space-y-5 xl:block", STICKY)} aria-label="Trong chương này">
          <div className="pt-[21px]">
            <p className="text-sm font-semibold tracking-wider text-muted-foreground uppercase">Trong chương này</p>
            <ul className="mt-3 space-y-1">
              {chapter.sections.map((s) => (
                <li key={s.id}>
                  <a
                    href={`#${s.id}`}
                    onClick={(e) => {
                      e.preventDefault();
                      scrollToSection(s.id);
                    }}
                    className={cn(
                      "block border-l-2 py-1 pl-3 text-sm leading-6 text-foreground/70 transition-colors hover:text-foreground",
                      active === s.id ? "border-primary font-medium text-foreground" : "border-transparent",
                    )}
                  >
                    {s.title}
                  </a>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl bg-muted/60 p-4">
            <p className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <CompassIcon className="size-4 text-muted-foreground" aria-hidden />
              Hướng dẫn trên từng trang
            </p>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">
              Mỗi trang đều có nút la bàn ở cụm nút đầu trang để mở tour riêng của trang đó. Ctrl / ⌘ + K mở tìm kiếm nhanh.
            </p>
            <button
              type="button"
              onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
              className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-foreground hover:text-primary"
            >
              <ArrowUpIcon className="size-4" aria-hidden />
              Về đầu trang
            </button>
          </div>
        </aside>
      </div>
    </main>
  );
}

function PagerLink({ id, dir }: { id: string; dir: "prev" | "next" }) {
  const c = CHAPTERS.find((x) => x.id === id);
  if (!c) return null;
  const isNext = dir === "next";
  return (
    <Link
      href={chapterHref(id)}
      scroll={false}
      className={cn("group rounded-xl border bg-card p-4 transition-colors hover:border-primary/40 hover:bg-muted/40", isNext && "text-right sm:col-start-2")}
    >
      <span className={cn("flex items-center gap-1.5 text-xs text-muted-foreground", isNext && "justify-end")}>
        {isNext ? null : <ArrowLeftIcon className="size-3.5" aria-hidden />}
        {isNext ? "Chương sau" : "Chương trước"}
        {isNext ? <ArrowRightIcon className="size-3.5" aria-hidden /> : null}
      </span>
      <span className="mt-1 block text-sm font-medium text-foreground group-hover:text-primary">
        {c.id}. {c.title}
      </span>
    </Link>
  );
}
