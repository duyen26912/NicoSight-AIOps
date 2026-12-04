"use client";

// "Xem Nico AI": đoạn video 12,5 giây dựng bằng giao diện (video.ts), tự phát lặp khi nằm trong màn hình, có tạm
// dừng, xem lại, chọn chương và tua. prefers-reduced-motion: không tự phát, mở sẵn màn tổng kết.
import { CheckIcon, MousePointer2Icon, PauseIcon, PlayIcon, RotateCcwIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { BTN_OUTLINE, FOCUS, Section } from "./ui";
import { CHAPTERS, chapterAt, cursorAt, DURATION, frameAt, SUMMARY_AT } from "./video";

const CARD = "rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_18px_40px_-24px_rgb(15_23_42/0.25)]";
const BOX = "rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5";
const SMALL = "text-[11px] font-semibold text-[#64748B]";
const PILL = "rounded-full bg-[#DBEAFE] px-2.5 py-1 text-[11px] font-bold whitespace-nowrap text-[#1D4ED8]";
const SEV = "shrink-0 rounded-full bg-[#DC2626] px-2.5 py-0.5 text-[10px] font-extrabold text-white";
const CONTROL = cn(BTN_OUTLINE, "h-9 gap-1.5 rounded-xl px-3 text-xs hover:translate-y-0");
const BUTTON = cn("rounded-xl px-3 py-2.5 text-xs font-bold transition-colors", FOCUS);
const SOLID = "bg-[#2563EB] text-white hover:bg-[#1D4ED8]";
const OUTLINE = "border border-[#E2E8F0] bg-white hover:border-[#2563EB]";

const appear = (on: boolean) => cn("transition-[opacity,translate] duration-500 motion-reduce:transition-none", on ? "opacity-100" : "translate-y-4 opacity-0");

export function WatchDemo() {
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [visible, setVisible] = useState(false);
  /** Khi đang tạm dừng, người xem tự bật / tắt bằng chứng và trạng thái duyệt. */
  const [manual, setManual] = useState({ evidence: false, approved: false });
  const [summaryEvidence, setSummaryEvidence] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const cursor = useRef<HTMLSpanElement>(null);
  const evidenceBtn = useRef<HTMLButtonElement>(null);
  const approveBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (reduced.matches) {
      const id = window.setTimeout(() => {
        setPlaying(false);
        setT(SUMMARY_AT);
      }, 0);
      return () => window.clearTimeout(id);
    }
    const viewer = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.2 });
    if (box.current) viewer.observe(box.current);
    return () => viewer.disconnect();
  }, []);

  useEffect(() => {
    if (!playing || !visible) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const passed = Math.max(0, now - last) / 1000;
      last = now;
      setT((v) => (v + passed) % DURATION);
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, visible]);

  const f = frameAt(t);
  const evidence = playing ? f.evidence : manual.evidence;
  const approved = playing ? f.approved : manual.approved;

  // Con trỏ ảo bám vị trí thật của hai nút (đổi theo bề rộng màn hình).
  useLayoutEffect(() => {
    const el = cursor.current;
    const path = playing ? cursorAt(t) : null;
    if (!el) return;
    if (!path || !stage.current || !evidenceBtn.current || !approveBtn.current) {
      el.style.opacity = "0";
      return;
    }
    const base = stage.current.getBoundingClientRect();
    const center = (node: HTMLElement) => {
      const r = node.getBoundingClientRect();
      return [r.left - base.left + r.width / 2, r.top - base.top + r.height / 2];
    };
    const [ex, ey] = center(evidenceBtn.current);
    const [ax, ay] = center(approveBtn.current);
    const x = ex + (1 - path.enter) * 60 + (ax - ex) * path.blend;
    const y = ey + (1 - path.enter) * 45 + (ay - ey) * path.blend;
    el.style.opacity = "1";
    el.style.transform = `translate(${x}px, ${y}px)`;
  }, [t, playing, evidence]);

  function pause() {
    if (!playing) return;
    setManual({ evidence: f.evidence, approved: f.approved });
    setPlaying(false);
  }

  function seek(to: number) {
    setT(to);
    const next = frameAt(to);
    setManual({ evidence: next.evidence, approved: next.approved });
  }

  function replay() {
    seek(0);
    setSummaryEvidence(false);
    setPlaying(true);
    setVisible(true);
  }

  const chapter = chapterAt(t);

  return (
    <Section id="watch" className="border-b border-[#E2E8F0] bg-[#F8FAFC] py-14 lg:py-16">
      <div ref={box}>
        <div className={cn(CARD, "flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3")}>
          <button type="button" onClick={() => (playing ? pause() : setPlaying(true))} className={CONTROL}>
            {playing ? <PauseIcon className="size-3.5" aria-hidden /> : <PlayIcon className="size-3.5" aria-hidden />}
            {playing ? "Tạm dừng" : "Phát"}
          </button>
          <button type="button" onClick={replay} className={CONTROL}>
            <RotateCcwIcon className="size-3.5" aria-hidden />
            Phát lại
          </button>
          <div className="hidden items-center gap-3 border-l border-[#E2E8F0] pl-3 md:flex">
            {CHAPTERS.map((c, i) => (
              <button
                key={c.label}
                type="button"
                aria-current={i === chapter ? "step" : undefined}
                onClick={() => seek(c.at)}
                className={cn("flex items-center gap-1.5 rounded text-xs", FOCUS, i === chapter ? "font-bold text-[#1D4ED8]" : "text-[#475569] hover:text-[#1D4ED8]")}
              >
                <span aria-hidden className={cn("size-2 rounded-full", i === chapter ? "bg-[#2563EB]" : "bg-[#CBD5E1]")} />
                {c.label}
              </button>
            ))}
          </div>
          <div className="flex min-w-48 flex-1 items-center justify-end gap-3">
            <span className="rounded-md border border-[#CBD5E1] px-2 py-0.5 text-[11px] font-medium whitespace-nowrap text-[#475569]">Mô phỏng</span>
            <input
              type="range"
              min={0}
              max={DURATION}
              step={0.1}
              value={t}
              onChange={(e) => {
                pause();
                seek(Math.min(Number(e.target.value), DURATION - 0.1));
              }}
              aria-label="Tua video"
              className={cn("h-1.5 w-full max-w-40 cursor-pointer rounded-full accent-[#2563EB]", FOCUS)}
            />
            <span className="shrink-0 font-mono text-[11px] text-[#64748B] tabular-nums">{t.toFixed(1).padStart(4, "0")}s / {DURATION}s</span>
          </div>
        </div>

        {/* Hai màn chồng trong cùng một ô lưới nên chiều cao không nhảy khi chuyển. */}
        <div className="mt-8 grid grid-cols-1">
          <div inert={f.summary} className={cn("col-start-1 row-start-1 grid min-w-0 items-center gap-10 transition-opacity duration-500 lg:grid-cols-[5fr_7fr]", f.summary && "invisible opacity-0")}>
            <div>
              <h2 id="watch-title" className="text-4xl leading-[1.15] tracking-tight sm:text-5xl">
                Xem Nico AI <span className="font-extrabold text-[#2563EB]">Chẩn đoán.</span>
              </h2>
              <p className="mt-5 text-lg text-[#475569] sm:text-xl">Có bằng chứng xác thực, không phỏng đoán</p>
              <div className="mt-5 flex flex-wrap gap-2 font-mono text-xs">
                <span className="rounded-full bg-[#DBEAFE] px-3 py-1 font-semibold text-[#1D4ED8]">inc_0042, payment-memory-leak</span>
                <span className="rounded-full border border-[#E2E8F0] bg-white px-3 py-1 text-[#475569]">Tool chỉ đọc</span>
              </div>
            </div>

            <div ref={stage} className="relative flex min-w-0 flex-col gap-5 lg:block lg:min-h-[470px]">
              <div className={cn(CARD, "w-full max-w-[420px] p-5 lg:absolute lg:bottom-0 lg:left-0", appear(f.incidents))}>
                <IncidentsHead />
                <div className="mt-5 grid grid-cols-[5rem_1fr] px-3 text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                  <span>Mức độ</span>
                  <span>Tiêu đề</span>
                </div>
                <div className={cn("mt-2 grid grid-cols-[5rem_1fr] items-center rounded-xl border px-3 py-2.5 transition-colors", f.selected ? "border-[#2563EB] bg-[#EFF6FF]" : "border-transparent")}>
                  <span className={cn(SEV, "w-fit")}>SEV-1</span>
                  <span className="truncate text-[13px] font-semibold">Checkout lỗi: paymentservice OOMKilled</span>
                </div>
                <div aria-hidden className="mt-4 space-y-3.5 px-3">
                  {["w-4/5", "w-3/4", "w-2/3"].map((w) => (
                    <div key={w} className="grid grid-cols-[5rem_1fr]">
                      <span className="h-3.5 w-11 rounded-full bg-[#E2E8F0]" />
                      <span className={cn("h-3.5 rounded-full bg-[#E2E8F0]", w)} />
                    </div>
                  ))}
                </div>
              </div>

              <div className={cn(CARD, "relative z-10 w-full max-w-[420px] p-5 sm:p-6 lg:ml-auto", appear(f.agent))}>
                <AgentHead badge="Đang hoạt động" />
                <div className={cn(BOX, "mt-4")}>
                  <div className={SMALL}>Nguyên nhân gốc (RCA)</div>
                  <p className="mt-1 min-h-11 text-sm leading-relaxed">
                    {f.typed}
                    {f.typing ? <span aria-hidden className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-[#2563EB] align-middle" /> : null}
                  </p>
                  <Bar value={f.grounding} />
                  <div className={cn("mt-1 flex justify-between font-mono text-[10.5px] transition-opacity", f.groundingLabel ? "opacity-100" : "opacity-0")}>
                    <span className="text-[#64748B]">Grounding: 100%</span>
                    <span className="font-bold text-[#1D4ED8]">m-17, l-03</span>
                  </div>
                </div>
                <div className={cn(BOX, "mt-3 transition-opacity", f.remediation ? "opacity-100" : "opacity-0")}>
                  <div className={SMALL}>Đề xuất khắc phục</div>
                  <div className="mt-1 font-mono text-xs font-bold text-[#1D4ED8] sm:text-[13px]">rollout_restart paymentservice (namespace boutique)</div>
                </div>
                {evidence ? <Evidence /> : null}
                <div className="mt-3.5 grid grid-cols-2 gap-3">
                  <button
                    ref={approveBtn}
                    type="button"
                    aria-pressed={approved}
                    onClick={() => {
                      pause();
                      setManual({ evidence, approved: !approved });
                    }}
                    className={cn(BUTTON, approved ? "bg-[#1E3A8A] text-white" : SOLID)}
                  >
                    {approved ? "Đã duyệt bởi lead1 (SoD đạt)" : "Duyệt"}
                  </button>
                  <button
                    ref={evidenceBtn}
                    type="button"
                    aria-pressed={evidence}
                    onClick={() => {
                      pause();
                      setManual({ approved, evidence: !evidence });
                    }}
                    className={cn(BUTTON, OUTLINE)}
                  >
                    Xem bằng chứng
                  </button>
                </div>
              </div>

              <span ref={cursor} aria-hidden className="pointer-events-none absolute top-0 left-0 z-20 opacity-0">
                <MousePointer2Icon className="size-6 fill-[#0F172A] text-white" />
              </span>
            </div>
          </div>

          <div inert={!f.summary} className={cn("col-start-1 row-start-1 min-w-0 transition-opacity duration-500", !f.summary && "invisible opacity-0")}>
            <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className={cn(CARD, "p-5")}>
                <IncidentsHead />
                <div className="mt-5 flex justify-between gap-2 px-1 text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                  <span>Mức độ, tiêu đề</span>
                  <span>Mới nhất</span>
                </div>
                <div className="mt-2 flex items-center gap-2 rounded-xl border-2 border-[#2563EB] bg-[#EFF6FF] p-3">
                  <span className={SEV}>SEV-1</span>
                  <span className="min-w-0 flex-1 truncate text-xs font-semibold">Checkout lỗi</span>
                  <span className="flex shrink-0 items-center gap-1 text-[11px] font-bold text-[#1D4ED8]">
                    <SparklesIcon className="size-3" aria-hidden />
                    Có đề xuất
                  </span>
                </div>
              </div>

              <div className={cn(CARD, "p-5")}>
                <AgentHead badge="Đang hoạt động" compact />
                <ul className="mt-5 space-y-3.5 text-xs">
                  {[
                    ["Đã phát hiện", "50 alert → 1"],
                    ["Đã phân loại", "Top-5 RRF"],
                    ["Đã chẩn đoán", "paymentservice, mem"],
                  ].map(([name, note]) => (
                    <li key={name} className="flex items-start gap-2.5">
                      <span className="grid size-5 shrink-0 place-items-center rounded-full bg-[#2563EB] text-white">
                        <CheckIcon className="size-3" aria-hidden />
                      </span>
                      <span className="pt-0.5">
                        <b>{name}</b> <span className="font-mono text-[11px] text-[#64748B]">({note})</span>
                      </span>
                    </li>
                  ))}
                  <li className="flex items-start gap-2.5">
                    <span aria-hidden className="size-5 shrink-0 rounded-full border-2 border-[#2563EB]" />
                    <span>
                      <b className="text-[#1D4ED8]">Đã đề xuất khắc phục</b>
                      <span className="block text-[11px] text-[#64748B]">Đang chờ Team Lead duyệt</span>
                    </span>
                  </li>
                </ul>
              </div>

              <div className={cn(CARD, "space-y-3 p-5")}>
                <AgentHead badge="Đang hoạt động" compact />
                <div className={BOX}>
                  <div className={SMALL}>Nguyên nhân gốc</div>
                  <p className="mt-1 text-xs leading-snug font-semibold">
                    Rò rỉ bộ nhớ ở <span className="text-[#1D4ED8]">paymentservice</span> lúc 01:52.
                  </p>
                  <div className="mt-2 flex items-center gap-2">
                    <Bar value={1} />
                    <span className="shrink-0 font-mono text-[10px] font-bold text-[#1D4ED8]">Grounding 100%</span>
                  </div>
                </div>
                <div className={BOX}>
                  <div className={SMALL}>Đề xuất khắc phục</div>
                  <div className="mt-1 font-mono text-xs font-bold break-words text-[#1D4ED8]">rollout_restart paymentservice (namespace boutique)</div>
                </div>
                {summaryEvidence ? <Evidence /> : null}
                <div className="grid grid-cols-2 gap-2">
                  <Link href="/login" className={cn(BUTTON, SOLID, "grid place-items-center text-center")}>
                    Duyệt
                  </Link>
                  <button
                    type="button"
                    aria-pressed={summaryEvidence}
                    onClick={() => {
                      pause();
                      setSummaryEvidence((v) => !v);
                    }}
                    className={cn(BUTTON, OUTLINE)}
                  >
                    Xem bằng chứng
                  </button>
                </div>
              </div>

              <div className={cn(CARD, "space-y-3 p-5")}>
                <AgentHead badge="Đã xử lý" compact done note="01:54, lead1 duyệt (SoD đạt)" />
                <div className="rounded-xl border border-[#2563EB] bg-[#EFF6FF] p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-extrabold text-[#1D4ED8]">ITOPS-03 Executor</div>
                      <div className="font-mono text-[11px] text-[#64748B]">rollout-restart-paymentservice</div>
                    </div>
                    <span className={PILL}>Thành công, 10s</span>
                  </div>
                  <ul className="mt-3 space-y-1.5 text-[11px]">
                    {[
                      ["Kiểm lại policy và dry-run (TOCTOU)", "1s"],
                      ["Restart 1 pod theo rolling update", "7s"],
                      ["Health check đạt, đã kiểm độ trễ checkout", "2s"],
                    ].map(([step, time]) => (
                      <li key={step} className="flex items-start gap-1.5">
                        <CheckIcon className="mt-0.5 size-3 shrink-0 text-[#2563EB]" aria-hidden />
                        <span className="flex-1">{step}</span>
                        <span className="font-mono text-[#64748B]">{time}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <Metric name="Độ trễ checkout" value="2.1 s → 180 ms" />
                <Metric name="Checkout lỗi" value="Về mức bình thường" />
                <div className="rounded-xl bg-[#DBEAFE] px-3 py-2.5 text-center text-xs font-bold text-[#1D4ED8]">Incident đã xử lý, audit #5531</div>
              </div>
            </div>

            <p aria-label="Xem Nico AI làm việc." className="mt-8 w-fit leading-none font-extrabold">
              <span aria-hidden className="block text-3xl text-[#2563EB]">Xem</span>
              <span aria-hidden className="relative block text-6xl font-black tracking-tighter sm:text-8xl">
                N<span className="text-[#2563EB]">i</span>co AI
                <SparklesIcon className="absolute -top-2 left-[0.75em] size-6 fill-[#2563EB] text-[#2563EB]" />
              </span>
              <span aria-hidden className="mt-1 block text-right text-3xl text-[#2563EB]">Làm việc.</span>
            </p>
          </div>
        </div>
      </div>
    </Section>
  );
}

function IncidentsHead() {
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-x-2">
        <h3 className="text-base font-bold">Incident</h3>
        <span className="text-[11px] text-[#64748B]">Vừa cập nhật</span>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
        <span className="rounded-full bg-[#0F172A] px-3 py-1 font-semibold text-white">Đang mở</span>
        {["Mới", "Đã nhận"].map((name) => (
          <span key={name} className="rounded-full border border-[#E2E8F0] px-3 py-1 text-[#475569]">{name}</span>
        ))}
      </div>
    </>
  );
}

function AgentHead({ badge, note = "SRE Agent đang xử lý", compact, done }: { badge: string; note?: ReactNode; compact?: boolean; done?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className={cn("grid shrink-0 place-items-center rounded-xl bg-[#2563EB] text-white", compact ? "size-8" : "size-10")}>
        <SparklesIcon className="size-4 fill-white" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 leading-tight">
        <div className="text-sm font-bold">Nico AI</div>
        <div className="mt-0.5 text-[11px] text-[#64748B]">{note}</div>
      </div>
      <span className={cn(PILL, done && "bg-[#1E3A8A] text-white", compact && !done && "px-2 text-[10px]")}>{badge}</span>
    </div>
  );
}

function Bar({ value }: { value: number }) {
  return (
    <div aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
      <div className="h-full origin-left rounded-full bg-[#2563EB]" style={{ transform: `scaleX(${value})` }} />
    </div>
  );
}

function Evidence() {
  return (
    <div className="mt-3 space-y-1 rounded-xl border border-l-4 border-[#E2E8F0] border-l-[#2563EB] bg-[#F8FAFC] p-3 font-mono text-[11px] animate-in fade-in motion-reduce:animate-none">
      <div><b className="text-[#1D4ED8]">m-17</b>: memory tăng liên tục từ 01:52</div>
      <div><b className="text-[#1D4ED8]">l-03</b>: OOMKilled ×3, exit 137</div>
      <div className="text-[#64748B]">Lan truyền: paymentservice → checkoutservice → frontend</div>
    </div>
  );
}

function Metric({ name, value }: { name: string; value: string }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs">
      <span className="text-[#64748B]">{name}</span>
      <span className="font-mono font-bold">{value}</span>
    </div>
  );
}
