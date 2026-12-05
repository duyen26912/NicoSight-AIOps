"use client";

// "Xem NicoSight": đoạn video dựng bằng giao diện (video.ts), tự phát MỘT lần khi nằm trong màn hình; thanh
// điều khiển ở đầu section có tạm dừng, phát lại và chọn chương. Bên trái là tiêu đề đổi theo màn, bên phải là các card chồng lên nhau, cuối cùng là
// màn tổng kết 4 card. prefers-reduced-motion: không tự phát, mở sẵn màn tổng kết.
import { CheckIcon, MousePointer2Icon, PauseIcon, PlayIcon, RotateCcwIcon, SparkleIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { BTN_OUTLINE, FOCUS, GUTTER, SECTION_LEAD } from "./ui";
import { CHAPTERS, chapterAt, cursorAt, DIAGNOSE_AT, DURATION, frameAt, RESOLVE_AT, SUMMARY_AT } from "./video";

const CARD = "rounded-3xl border border-[#EEF2F7] bg-white shadow-[0_24px_60px_-28px_rgb(15_23_42/0.28)]";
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
  const frame = useRef<HTMLDivElement>(null);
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

  // Màn hình rộng thì phóng cả khung (chữ lẫn card) cho lấp gần hết bề ngang, miễn còn vừa chiều cao.
  useEffect(() => {
    const fit = () => {
      if (!frame.current) return;
      const wide = (window.innerWidth - 64) / 1280;
      const tall = (window.innerHeight - 155) / 520;
      const zoom = String(Math.max(1, Math.min(wide, tall)));
      frame.current.style.zoom = zoom;
      // Cỡ tiêu đề chia lại cho zoom để bằng tiêu đề các section khác.
      frame.current.style.setProperty("--zoom", zoom);
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  /** Chỉ phát một lần: tới cuối thì đứng lại ở màn tổng kết, muốn xem lại bấm "Phát lại". */
  const running = playing && t < DURATION;

  useEffect(() => {
    if (!running || !visible) return;
    let last = performance.now();
    let id = requestAnimationFrame(function tick(now) {
      const passed = Math.max(0, now - last) / 1000;
      last = now;
      setT((v) => Math.min(v + passed, DURATION));
      id = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(id);
  }, [running, visible]);

  const f = frameAt(t);
  const evidence = running ? f.evidence : manual.evidence;
  const approved = running ? f.approved : manual.approved;

  // Con trỏ ảo bám vị trí thật của hai nút (đổi theo bề rộng màn hình).
  useLayoutEffect(() => {
    const el = cursor.current;
    const path = running ? cursorAt(t) : null;
    if (!el) return;
    if (!path || !stage.current || !evidenceBtn.current || !approveBtn.current) {
      el.style.opacity = "0";
      return;
    }
    const base = stage.current.getBoundingClientRect();
    // Khung có thể đang được phóng (zoom): đổi toạ độ màn hình về toạ độ bên trong khung.
    const scale = base.width / stage.current.offsetWidth || 1;
    const center = (node: HTMLElement) => {
      const r = node.getBoundingClientRect();
      return [(r.left - base.left + r.width / 2) / scale, (r.top - base.top + r.height / 2) / scale];
    };
    const [ex, ey] = center(evidenceBtn.current);
    const [ax, ay] = center(approveBtn.current);
    const x = ex + (1 - path.enter) * 60 + (ax - ex) * path.blend;
    const y = ey + (1 - path.enter) * 45 + (ay - ey) * path.blend;
    el.style.opacity = "1";
    el.style.transform = `translate(${x}px, ${y}px)`;
  }, [t, running, evidence]);

  function pause() {
    if (!running) return;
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
  const scene = CHAPTERS[chapter];
  /** Màn của card NicoSight: phân loại, chẩn đoán và duyệt, khắc phục. */
  const step = t >= RESOLVE_AT ? "resolve" : t >= DIAGNOSE_AT ? "diagnose" : "triage";

  return (
    <section id="watch" aria-labelledby="watch-title" className={cn("flex min-h-[calc(100svh-65px)] scroll-mt-16 flex-col overflow-hidden bg-[#FCFDFF] bg-[radial-gradient(55%_65%_at_5%_55%,rgb(37_99_235/0.09),transparent)] py-4", GUTTER)}>
      <div ref={box} className="flex w-full flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <button type="button" onClick={() => (running ? pause() : t < DURATION ? setPlaying(true) : replay())} className={CONTROL}>
            {running ? <PauseIcon className="size-3.5" aria-hidden /> : <PlayIcon className="size-3.5" aria-hidden />}
            {running ? "Tạm dừng" : "Phát"}
          </button>
          <button type="button" onClick={replay} className={CONTROL}>
            <RotateCcwIcon className="size-3.5" aria-hidden />
            Phát lại
          </button>
          <div className="flex flex-wrap items-center gap-3 border-[#E2E8F0] sm:border-l sm:pl-3">
            {CHAPTERS.map((c, i) => (
              <button
                key={c.label}
                type="button"
                aria-current={i === chapter ? "step" : undefined}
                onClick={() => {
                  seek(c.at);
                  setPlaying(true);
                }}
                className={cn("flex items-center gap-1.5 rounded text-xs", FOCUS, i === chapter ? "font-bold text-[#1D4ED8]" : "text-[#475569] hover:text-[#1D4ED8]")}
              >
                <span aria-hidden className={cn("size-2 rounded-full", i === chapter ? "bg-[#2563EB]" : "bg-[#CBD5E1]")} />
                {c.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-1 flex-col justify-center pt-4">
        <div ref={frame}>
        {/* Hai màn chồng trong cùng một ô lưới nên chiều cao không nhảy khi chuyển. */}
        <div className="grid grid-cols-1">
          <div inert={f.summary} className={cn("col-start-1 row-start-1 mx-auto grid w-full max-w-6xl min-w-0 items-center gap-10 transition-opacity duration-500 max-lg:content-start lg:grid-cols-[1.4fr_1fr]", f.summary && "invisible opacity-0")}>
            <div>
              <h2 id="watch-title" className="text-[length:clamp(1.25rem,6.5vw,2.25rem)] leading-[1.2] tracking-tight whitespace-nowrap lg:text-[length:calc(2.75rem/var(--zoom,1))] xl:text-[length:calc(3.25rem/var(--zoom,1))]">
                Xem NicoSight{" "}
                <span key={scene.word} className="inline-block font-extrabold text-[#2563EB] animate-in fade-in slide-in-from-bottom-2 duration-500 motion-reduce:animate-none">
                  {scene.word}
                </span>
              </h2>
              <p className={cn(SECTION_LEAD, "mx-0 mt-4 min-h-7 text-left sm:min-h-8")}>{scene.lead}</p>
              <div className="mt-5 flex flex-wrap gap-2 font-mono text-xs">
                <span className="rounded-full bg-[#DBEAFE] px-3 py-1 font-semibold text-[#1D4ED8]">inc_0042, payment-memory-leak</span>
                <span className="rounded-full border border-[#E2E8F0] bg-white px-3 py-1 text-[#475569]">Tool chỉ đọc</span>
              </div>
            </div>

            <div ref={stage} className="relative flex min-w-0 flex-col gap-5 lg:block lg:h-[480px]">
              {/* Danh sách incident: đứng giữa ở màn đầu, sau đó lùi xuống làm nền cho card NicoSight. */}
              <div className={cn("w-full origin-top-left transition-[top,scale] duration-700 ease-out motion-reduce:transition-none lg:absolute lg:left-0", f.agent ? "max-lg:hidden lg:top-[150px] lg:scale-[0.86]" : "lg:top-[70px]")}>
                <div className={cn(CARD, "p-5 sm:p-7", appear(f.incidents))}>
                  <IncidentsHead />
                  <div className="mt-6 grid grid-cols-[4.5rem_1fr_auto] gap-2 px-3 text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                    <span>Mức độ</span>
                    <span>Tiêu đề</span>
                    <span>Mới nhất</span>
                  </div>
                  <div className={cn("mt-2 grid grid-cols-[4.5rem_1fr_auto] items-center gap-2 rounded-xl border px-3 py-3 transition-colors", f.selected ? "border-[#2563EB] bg-[#EFF6FF]" : "border-transparent")}>
                    <span className={cn(SEV, "w-fit")}>SEV-1</span>
                    <span className="text-xs leading-snug font-semibold">Checkout lỗi: paymentservice OOMKilled</span>
                    <span className="flex items-center gap-1 text-[11px] font-bold whitespace-nowrap text-[#1D4ED8]">
                      <SparklesIcon className="size-3" aria-hidden />
                      {f.proposed ? "Có đề xuất" : "50 alert → 1"}
                    </span>
                  </div>
                  <div aria-hidden className="mt-5 space-y-6 px-3">
                    {[0, 1, 2].map((row) => (
                      <div key={row} className="grid grid-cols-[4.5rem_1fr_4.5rem] gap-2">
                        <span className="h-4 w-12 rounded-full bg-[#E2E8F0]" />
                        <span className="h-4 w-11/12 rounded-full bg-[#E2E8F0]" />
                        <span className="h-4 rounded-full bg-[#E2E8F0]" />
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className={cn("relative z-10 w-full max-w-[410px] lg:absolute lg:top-0 lg:-right-2", appear(f.agent), !f.agent && "pointer-events-none max-lg:hidden")}>
                <div key={step} className={cn(CARD, "p-5 animate-in fade-in slide-in-from-bottom-3 duration-500 motion-reduce:animate-none sm:p-6")}>
                  {step === "triage" ? (
                    <>
                      <AgentHead badge="Đang hoạt động" />
                      <Timeline steps={f.steps} proposed={f.proposed} />
                    </>
                  ) : null}

                  {step === "diagnose" ? (
                    <>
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
                        <div className="mt-1 font-mono text-xs font-bold text-[#1D4ED8]">rollout_restart paymentservice (namespace boutique)</div>
                      </div>
                      {evidence ? <Evidence /> : null}
                      <div className="mt-3.5 grid grid-cols-[1.35fr_1fr] gap-3">
                        <button
                          ref={approveBtn}
                          type="button"
                          aria-pressed={approved}
                          onClick={() => {
                            pause();
                            setManual({ evidence, approved: !approved });
                          }}
                          className={cn(BUTTON, approved ? "bg-[#1E3A8A] px-1 whitespace-nowrap text-white" : SOLID)}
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
                    </>
                  ) : null}

                  {step === "resolve" ? (
                    <div className="space-y-3">
                      <AgentHead badge={f.resolved ? "Đã xử lý" : "Đang chạy"} done={f.resolved} note="01:54, lead1 duyệt (SoD đạt)" />
                      <p className="text-sm font-semibold">
                        Chạy <span className="text-[#1D4ED8]">rollout_restart</span> trên paymentservice.
                      </p>
                      <Outcome runs={f.runs} resolved={f.resolved} />
                    </div>
                  ) : null}
                </div>
              </div>

              <span ref={cursor} aria-hidden className="pointer-events-none absolute top-0 left-0 z-20 opacity-0">
                <MousePointer2Icon className="size-6 fill-[#0F172A] text-white" />
              </span>
            </div>
          </div>

          <div inert={!f.summary} className={cn("relative col-start-1 row-start-1 flex min-w-0 flex-col justify-center transition-opacity duration-500 lg:min-h-[480px] lg:justify-start lg:pt-2", !f.summary && "invisible opacity-0")}>
            <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className={cn(CARD, "p-5")}>
                <IncidentsHead />
                <div className="mt-5 flex justify-between gap-2 px-1 text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                  <span>Mức độ, tiêu đề</span>
                  <span>Mới nhất</span>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2 rounded-xl border-2 border-[#2563EB] bg-[#EFF6FF] p-3">
                  <span className={SEV}>SEV-1</span>
                  <span className="flex-1 text-xs font-semibold whitespace-nowrap">Checkout lỗi</span>
                  <span className="flex shrink-0 items-center gap-1 text-[11px] font-bold text-[#1D4ED8]">
                    <SparklesIcon className="size-3" aria-hidden />
                    Có đề xuất
                  </span>
                </div>
              </div>

              <div className={cn(CARD, "p-5")}>
                <AgentHead badge="Đang hoạt động" compact />
                <Timeline steps={3} proposed />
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
                <Outcome runs={3} resolved />
              </div>
            </div>

            <p aria-label="Xem NicoSight làm việc." className="mt-6 w-fit leading-none font-extrabold lg:absolute lg:top-[320px] lg:left-0 lg:mt-0 xl:top-[285px]">
              <span aria-hidden className="block text-3xl text-[#2563EB]">Xem</span>
              <span aria-hidden className="mt-2 block text-5xl font-black tracking-tighter sm:text-7xl xl:text-[5.25rem]">
                N
                {/* Chữ i không chấm (ı), ngôi sao đứng đúng chỗ dấu chấm. */}
                <span className="relative -mr-[0.05em] inline-block tracking-normal text-[#2563EB]">
                  ı
                  <SparkleIcon className="absolute top-[-0.01em] left-1/2 size-[0.26em] -translate-x-1/2 fill-[#2563EB]" />
                </span>
                coSight
              </span>
              <span aria-hidden className="mt-2 block text-right text-3xl text-[#2563EB]">Làm việc.</span>
            </p>
          </div>
        </div>
        </div>
        </div>
      </div>
    </section>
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
        <div className="text-sm font-bold">NicoSight</div>
        <div className="mt-0.5 text-[11px] text-[#64748B]">{note}</div>
      </div>
      <span className={cn(PILL, done && "bg-[#1E3A8A] text-white", compact && !done && "px-2 text-[10px]")}>{badge}</span>
    </div>
  );
}

/** Các bước phân loại: `steps` bước đã xong, `proposed` khi đã tới đề xuất khắc phục. */
function Timeline({ steps, proposed }: { steps: number; proposed: boolean }) {
  return (
    <ul className="mt-5 space-y-3.5 text-xs">
      {[
        ["Đã phát hiện", "50 alert → 1"],
        ["Đã phân loại", "Top-5 RRF"],
        ["Đã chẩn đoán", "paymentservice, mem"],
      ].map(([name, note], i) => (
        <li key={name} className={cn("flex items-start gap-2.5", appear(i < steps))}>
          <span className="grid size-5 shrink-0 place-items-center rounded-full bg-[#2563EB] text-white">
            <CheckIcon className="size-3" aria-hidden />
          </span>
          <span className="pt-0.5">
            <b>{name}</b> <span className="font-mono text-[11px] text-[#64748B]">({note})</span>
          </span>
        </li>
      ))}
      <li className={cn("flex items-start gap-2.5", appear(proposed))}>
        <span aria-hidden className="size-5 shrink-0 rounded-full border-2 border-[#2563EB]" />
        <span>
          <b className="text-[#1D4ED8]">Đã đề xuất khắc phục</b>
          <span className="block text-[11px] text-[#64748B]">Đang chờ Team Lead duyệt</span>
        </span>
      </li>
    </ul>
  );
}

/** Kết quả Executor: `runs` bước đã chạy xong, `resolved` khi incident đã đóng. */
function Outcome({ runs, resolved }: { runs: number; resolved: boolean }) {
  return (
    <>
      <div className="rounded-xl border border-[#2563EB] bg-[#EFF6FF] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-xs font-extrabold text-[#1D4ED8]">ITOPS-03 Executor</div>
            <div className="font-mono text-[11px] text-[#64748B]">rollout-restart-paymentservice</div>
          </div>
          <span className={PILL}>{resolved ? "Thành công, 10s" : "Đang chạy"}</span>
        </div>
        <ul className="mt-3 space-y-1.5 text-[11px]">
          {[
            ["Kiểm lại policy và dry-run (TOCTOU)", "1s"],
            ["Restart 1 pod theo rolling update", "7s"],
            ["Health check đạt, đã kiểm độ trễ checkout", "2s"],
          ].map(([name, time], i) => (
            <li key={name} className={cn("flex items-start gap-1.5", appear(i < runs))}>
              <CheckIcon className="mt-0.5 size-3 shrink-0 text-[#2563EB]" aria-hidden />
              <span className="flex-1">{name}</span>
              <span className="font-mono text-[#64748B]">{time}</span>
            </li>
          ))}
        </ul>
      </div>
      <div className={cn("space-y-3", appear(resolved))}>
        <Metric name="Độ trễ checkout" value="2.1 s → 180 ms" />
        <Metric name="Checkout lỗi" value="Về mức bình thường" />
        <div className="rounded-xl bg-[#DBEAFE] px-3 py-2.5 text-center text-xs font-bold text-[#1D4ED8]">Incident đã xử lý, audit #5531</div>
      </div>
    </>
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
