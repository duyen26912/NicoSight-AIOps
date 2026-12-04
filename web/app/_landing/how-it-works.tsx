"use client";

// "Cách hoạt động" theo trang 3 và 4 tài liệu ITOPS-03 Platform Guide: vòng đời 6 bước dạng vòng tròn, bên dưới là
// phần cuộn đọc từng bước, một bên hình (dính theo màn hình) một bên chữ. Hình là minh họa, không phải số liệu thật.
import { BotIcon, CheckIcon, SparklesIcon, UserCheckIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { STEPS } from "./content";
import { FOCUS, Section } from "./ui";

/** Vị trí 6 nút trên vòng tròn (viewBox 440 × 360, tâm 220,180, bán kính 115), từ 12 giờ theo chiều kim đồng hồ. */
const NODES = [
  { x: 220, y: 65, label: "bottom-full left-1/2 mb-1 -translate-x-1/2" },
  { x: 319.6, y: 122.5, label: "top-1/2 left-full ml-1 -translate-y-1/2" },
  { x: 319.6, y: 237.5, label: "top-1/2 left-full ml-1 -translate-y-1/2" },
  { x: 220, y: 295, label: "top-full left-1/2 mt-1 -translate-x-1/2" },
  { x: 120.4, y: 237.5, label: "top-1/2 right-full mr-1 -translate-y-1/2" },
  { x: 120.4, y: 122.5, label: "top-1/2 right-full mr-1 -translate-y-1/2" },
];

const HINT = "Rê chuột hoặc bấm vào một bước trên vòng tròn để xem vai trò và cuộn tới chi tiết.";

export function HowItWorks() {
  const [active, setActive] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const blocks = useRef<(HTMLLIElement | null)[]>([]);

  // Bước đang đọc = khối chữ đi ngang giữa màn hình.
  useEffect(() => {
    const viewer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.step));
      },
      { rootMargin: "-50% 0px -49% 0px" },
    );
    for (const el of blocks.current) if (el) viewer.observe(el);
    return () => viewer.disconnect();
  }, []);

  function jump(i: number) {
    setActive(i);
    blocks.current[i]?.scrollIntoView({ block: "center" });
  }

  return (
    <>
      <Section id="how">
        <div data-reveal className="text-center">
          <h2 id="how-title" className="text-2xl leading-snug font-bold tracking-tight text-balance sm:text-4xl sm:leading-snug lg:text-[2.75rem]">
            <span className="block lg:whitespace-nowrap">Xem Nico AI xử lý mọi sự cố:</span>
            <span className="block lg:whitespace-nowrap">từ tín hiệu đầu tiên đến xác nhận khắc phục</span>
          </h2>
          <p className="mx-auto mt-6 max-w-2xl text-base leading-7 text-[#475569] sm:text-lg sm:leading-8">
            Nico AI kết nối với hệ sinh thái giám sát trên cụm k3s để lọc tín hiệu giữa nhiễu alert, điều phối đúng SRE và
            Team Lead, chẩn đoán nguyên nhân gốc có bằng chứng, đề xuất khắc phục qua cổng phê duyệt HITL và học hỏi sau
            mỗi sự cố bằng RAG.
          </p>
        </div>

        <div data-reveal className="mx-auto mt-14 w-full max-w-[460px]">
          <div className="relative mx-auto aspect-[440/360] w-full">
            <svg viewBox="0 0 440 360" aria-hidden className="size-full">
              <circle cx="220" cy="180" r="115" fill="none" stroke="#2563EB" strokeWidth="3.5" />
              <g className="origin-[220px_180px] motion-safe:animate-[spin_9s_linear_infinite]">
                <circle cx="220" cy="65" r="11" fill="#2563EB" opacity="0.22" />
                <circle cx="220" cy="65" r="5" fill="#2563EB" />
              </g>
            </svg>
            {STEPS.map((s, i) => (
              <button
                key={s.key}
                type="button"
                onClick={() => jump(i)}
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                style={{ left: `${(NODES[i].x / 440) * 100}%`, top: `${(NODES[i].y / 360) * 100}%` }}
                className={cn("group absolute grid size-8 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full", FOCUS)}
              >
                <span aria-hidden className="size-3.5 rounded-full bg-[#2563EB] transition-transform group-hover:scale-150" />
                <span className={cn("absolute text-xs font-bold whitespace-nowrap text-[#1D4ED8] sm:text-sm", NODES[i].label)}>{s.key}</span>
              </button>
            ))}
          </div>
          <p aria-live="polite" className={cn("mx-auto mt-4 min-h-16 rounded-2xl border border-[#E2E8F0] px-5 py-3 text-center text-sm leading-5", hover === null ? "bg-[#F8FAFC] text-[#475569]" : "bg-[#EFF6FF] text-[#1D4ED8]")}>
            {hover === null ? (
              HINT
            ) : (
              <>
                <b>{STEPS[hover].key}:</b> {STEPS[hover].tip}
              </>
            )}
          </p>
        </div>
      </Section>

      <div className="border-y border-[#E2E8F0] bg-[#F8FAFC] px-5 pb-10 sm:px-8">
        <div className="mx-auto max-w-6xl">
          <div className="sticky top-16 z-30 border-b border-[#E2E8F0] bg-[#F8FAFC]/95 py-4 backdrop-blur">
            <div className="relative max-w-2xl">
              <div aria-hidden className="absolute top-[8px] right-[8.33%] left-[8.33%] h-0.5 bg-[#E2E8F0]">
                <div className="h-full origin-left bg-[#2563EB] transition-transform duration-300 motion-reduce:transition-none" style={{ transform: `scaleX(${active / (STEPS.length - 1)})` }} />
              </div>
              <ol className="relative grid grid-cols-6">
                {STEPS.map((s, i) => (
                  <li key={s.key}>
                    <button type="button" aria-current={i === active ? "step" : undefined} onClick={() => jump(i)} className={cn("flex w-full flex-col items-center gap-1.5 rounded-lg", FOCUS)}>
                      <span aria-hidden className={cn("size-[18px] rounded-full border-2 transition-colors", i < active ? "border-[#2563EB] bg-[#2563EB]" : i === active ? "border-[#2563EB] bg-white" : "border-[#CBD5E1] bg-white")} />
                      <span className={cn("text-[10px] whitespace-nowrap sm:text-xs", i === active ? "font-extrabold text-[#1D4ED8]" : i < active ? "font-semibold text-[#1D4ED8]" : "text-[#64748B]")}>{s.key}</span>
                    </button>
                  </li>
                ))}
              </ol>
            </div>
          </div>

          <div className="grid gap-10 lg:grid-cols-[5fr_7fr] lg:gap-14">
            <div className="hidden lg:block">
              <div className="sticky top-48 mt-14 mb-14">
                <Visual step={active} />
              </div>
            </div>
            <ol>
              {STEPS.map((s, i) => (
                <li
                  key={s.key}
                  data-step={i}
                  ref={(el) => {
                    blocks.current[i] = el;
                  }}
                  className={cn("flex flex-col justify-center py-10 transition-opacity duration-300 lg:min-h-[62vh]", i !== active && "lg:opacity-35")}
                >
                  <p className="text-xs font-bold tracking-wide text-[#2563EB] uppercase">
                    Bước {i + 1} / {STEPS.length}, {s.tag}
                  </p>
                  <h3 className="mt-3 text-2xl leading-snug font-extrabold tracking-tight sm:text-3xl sm:leading-snug">
                    {s.key}: {s.title}
                  </h3>
                  <p className="mt-4 text-base leading-7 text-[#475569]">{s.text}</p>
                  <div className="mt-6 lg:hidden">
                    <Visual step={i} />
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </>
  );
}

const TILE = "rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4";
const CHIP = "rounded-full bg-[#DBEAFE] px-2.5 py-1 text-[11px] font-bold text-[#1D4ED8]";

function Visual({ step }: { step: number }) {
  return (
    <figure className="flex min-h-96 flex-col rounded-3xl border border-[#E2E8F0] bg-white p-5 shadow-[0_30px_60px_-36px_rgb(15_23_42/0.35)] sm:p-7">
      <div key={step} className="flex flex-1 animate-in flex-col justify-center gap-3 text-xs duration-500 fade-in slide-in-from-bottom-2 motion-reduce:animate-none">
        {VISUALS[step]}
      </div>
      <figcaption className="mt-4 text-center text-[11px] text-[#94A3B8]">Hình minh họa</figcaption>
    </figure>
  );
}

const Dash = () => <span aria-hidden className="mx-auto h-5 border-l-2 border-dashed border-[#2563EB]" />;

function Tile({ title, children, blue }: { title: ReactNode; children?: ReactNode; blue?: boolean }) {
  return (
    <div className={cn(TILE, blue && "border-[#2563EB] bg-[#EFF6FF]")}>
      <div className={cn("font-bold", blue && "text-[#1D4ED8]")}>{title}</div>
      {children ? <div className="mt-1.5 leading-5 text-[#64748B]">{children}</div> : null}
    </div>
  );
}

const VISUALS: ReactNode[] = [
  <>
    <div className="mx-auto rounded-2xl border border-[#E2E8F0] px-6 py-4 text-center shadow-md">
      <div className="text-xl font-black">Nico AI</div>
      <div className="text-[11px] font-semibold text-[#64748B]">SRE Agent</div>
    </div>
    <Dash />
    <span className="mx-auto rounded-xl bg-[#2563EB] px-5 py-2 font-bold text-white">Kết nối</span>
    <Dash />
    <ul className={cn(TILE, "flex flex-wrap justify-center gap-2")}>
      {["Prometheus", "Alertmanager", "OTel", "Jaeger", "K8s API", "PagerDuty mock"].map((n) => (
        <li key={n} className="rounded-xl border border-[#E2E8F0] bg-white px-3 py-2 font-mono text-[11px] font-bold">{n}</li>
      ))}
    </ul>
  </>,
  <>
    <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
      <span className="rounded-lg bg-red-100 px-2.5 py-1 font-bold text-red-600">50 alert thô</span>
      <span className="font-bold text-[#2563EB]">→ grouping.py →</span>
      <span className="rounded-lg bg-[#DBEAFE] px-2.5 py-1 font-bold text-[#1D4ED8]">1 incident</span>
    </div>
    <Tile title="Bộ phát hiện bất thường nền (Robust Z-score)">
      <span className="font-mono">z = 15, k = 2, theo dõi 3 golden signals mỗi 30 giây</span>
      <span aria-hidden className="mt-3 block h-2 overflow-hidden rounded-full bg-[#E2E8F0]">
        <span className="block h-full w-[98%] rounded-full bg-[#2563EB]" />
      </span>
      <span className="mt-2 flex flex-wrap justify-between gap-2 font-mono font-bold text-[#1D4ED8]">
        <span>inc_0042, payment-memory-leak</span>
        <span>Giảm 98% nhiễu</span>
      </span>
    </Tile>
  </>,
  <>
    <div className="text-[10px] font-extrabold tracking-widest text-[#64748B] uppercase">Luồng điều phối</div>
    <div className={cn(TILE, "flex items-center gap-2.5 font-bold")}>
      <span className="rounded-full bg-[#DC2626] px-2.5 py-0.5 text-[10px] text-white">SEV-1</span>
      Incident mới, hiện realtime qua WebSocket
    </div>
    <div className="space-y-2.5 border-l-2 border-dashed border-[#2563EB] pl-5">
      <div className="flex items-center gap-2.5 rounded-xl border-2 border-[#2563EB] p-3 font-bold text-[#1D4ED8]">
        <BotIcon className="size-4 shrink-0" aria-hidden />
        Nico AI Investigator (chỉ đọc)
      </div>
      <div className="flex items-center gap-2.5 rounded-xl border-2 border-[#2563EB] p-3 font-bold">
        <UserCheckIcon className="size-4 shrink-0 text-[#2563EB]" aria-hidden />
        <span>
          Chỉ huy sự cố: <code className="text-[#1D4ED8]">sre1</code>, người duyệt: <code className="text-[#1D4ED8]">lead1</code>
        </span>
      </div>
    </div>
  </>,
  <>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="font-bold">Top-5 suspects</span>
      <span className={CHIP}>Grounding 100%</span>
    </div>
    <ol className={cn(TILE, "space-y-2.5")}>
      {[
        ["paymentservice", "w-full"],
        ["checkoutservice", "w-3/5"],
        ["frontend", "w-2/5"],
        ["cartservice", "w-1/4"],
        ["redis-cart", "w-1/6"],
      ].map(([name, width], i) => (
        <li key={name} className="grid grid-cols-[1rem_7.5rem_1fr] items-center gap-2 font-mono">
          <span className="text-[#64748B]">{i + 1}</span>
          <span className={cn(i === 0 && "font-bold text-[#1D4ED8]")}>{name}</span>
          <span aria-hidden className={cn("h-2 rounded-full", width, i === 0 ? "bg-[#2563EB]" : "bg-[#BFDBFE]")} />
        </li>
      ))}
    </ol>
    <div className={cn(TILE, "py-2.5 font-mono text-[#64748B]")}>
      Lan truyền: <b className="text-[#1D4ED8]">paymentservice → checkoutservice → frontend</b>
    </div>
  </>,
  <>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="font-extrabold">Cổng HITL, đề xuất p_102</span>
      <span className={CHIP}>SoD: lead1 khác sre1</span>
    </div>
    <div className={cn(TILE, "space-y-2 font-mono")}>
      <div className="font-bold text-[#1D4ED8]">rollout_restart paymentservice (boutique)</div>
      <div className="flex items-center gap-1.5">
        <CheckIcon className="size-3.5 text-[#2563EB]" aria-hidden />
        Dry-run: đạt
      </div>
      <div className="text-[#64748B]">Có blast radius và kế hoạch rollback</div>
    </div>
    <Tile blue title="Audit log nối chuỗi SHA-256">Mỗi bản ghi mang hash của bản ghi trước, sửa hay xoá đều bị phát hiện.</Tile>
  </>,
  <>
    <Tile title="Bản nháp post-mortem tự động">4 phần Markdown, dựng từ timeline và audit log.</Tile>
    <Tile blue title="Kho tri thức RAG (pgvector)">Runbook, sự cố tập Train và lý do từ chối của Team Lead. Không dùng dữ liệu Dev / Test.</Tile>
    <div className="flex items-center gap-2.5 rounded-xl bg-[#DBEAFE] p-3 font-bold text-[#1D4ED8]">
      <SparklesIcon className="size-4 shrink-0" aria-hidden />
      Lần chẩn đoán sau dùng lại bài học này
    </div>
  </>,
];
