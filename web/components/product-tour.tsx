"use client";

// Tour hướng dẫn lần đầu (G5-39): lời chào, rồi từng bước làm nổi một mục sidebar kèm card giải thích.
// - Tự mở một lần sau khi đăng nhập (đã xem lưu localStorage theo username, lib/tour.ts); mở lại từ Cài đặt (useProductTour().start).
// - Bàn phím: Esc đóng, mũi tên trái / phải chuyển bước, Tab xoay vòng trong card (focus trap), trả focus về chỗ cũ khi đóng.
// - Mục sidebar được tìm bằng thuộc tính data-tour="<href>" (app-sidebar.tsx). Sidebar thu gọn vẫn làm nổi ô icon.
//   Không thấy mục (mobile: sidebar là menu trượt đang đóng) thì card nằm giữa màn hình, không có vùng sáng.
import { ArrowRightIcon, InfoIcon, XIcon } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { TourArtwork } from "@/components/tour-illustrations";
import { Button } from "@/components/ui/button";
import { accountName } from "@/lib/account-name";
import { useAuth } from "@/lib/auth";
import {
  hasSeenTour,
  isLastStep,
  markTourSeen,
  nextIndex,
  prevIndex,
  primaryLabel,
  TOUR_LENGTH,
  TOUR_STEPS,
  TOUR_WELCOME,
} from "@/lib/tour";
import { cn } from "@/lib/utils";

interface TourContextValue {
  /** Mở lại tour từ lời chào. */
  start: () => void;
}

const TourContext = createContext<TourContextValue>({ start: () => {} });
export const useProductTour = () => useContext(TourContext);

const AUTO_OPEN_DELAY_MS = 800;
const CARD_WIDTH = 384; // 24rem
const GAP = 20;
const MARGIN = 12;
const DESKTOP_MIN = 768;
const FOCUSABLE = "button:not([disabled]), a[href], [tabindex]:not([tabindex='-1'])";

function getStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** Hộp của mục sidebar đang được làm nổi; null nếu không có hoặc đang ẩn. */
function measureTarget(href: string | null): Box | null {
  if (!href) return null;
  const el = document.querySelector<HTMLElement>(`[data-tour="${href}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0) return null;
  return { left: r.left, top: r.top, width: r.width, height: r.height };
}

export function ProductTourProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const username = user?.username ?? null;
  // 0 = lời chào, 1..TOUR_LENGTH = các bước; null = đóng.
  const [stage, setStage] = useState<number | null>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  const open = useCallback(() => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setStage(0);
  }, []);

  const close = useCallback(() => {
    if (username) markTourSeen(getStorage(), username);
    setStage(null);
    const el = returnFocus.current;
    returnFocus.current = null;
    if (el && document.contains(el)) el.focus();
  }, [username]);

  // Tự mở lần đầu: chờ trang vẽ xong để vùng sáng đo đúng.
  useEffect(() => {
    if (!username || hasSeenTour(getStorage(), username)) return;
    const t = window.setTimeout(open, AUTO_OPEN_DELAY_MS);
    return () => window.clearTimeout(t);
  }, [username, open]);

  const value = useMemo(() => ({ start: open }), [open]);

  return (
    <TourContext.Provider value={value}>
      {children}
      {stage !== null && username ? <TourOverlay stage={stage} setStage={setStage} onClose={close} name={accountName(user!)} /> : null}
    </TourContext.Provider>
  );
}

function TourOverlay({ stage, setStage, onClose, name }: { stage: number; setStage: (n: number) => void; onClose: () => void; name: string }) {
  const welcome = stage === 0;
  const index = stage - 1;
  const step = welcome ? TOUR_WELCOME : TOUR_STEPS[index];
  const cardRef = useRef<HTMLDivElement>(null);
  const primaryRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const descId = useId();
  const [target, setTarget] = useState<Box | null>(null);
  const [cardH, setCardH] = useState(0);
  const [viewport, setViewport] = useState({ w: 1024, h: 768 });

  const finish = onClose;
  const goNext = useCallback(() => {
    if (welcome) setStage(1);
    else if (isLastStep(index)) finish();
    else setStage(nextIndex(index) + 1);
  }, [welcome, index, setStage, finish]);
  const goBack = useCallback(() => {
    if (!welcome) setStage(index === 0 ? 0 : prevIndex(index) + 1);
  }, [welcome, index, setStage]);

  // Đo mục sidebar; đo lại khi đổi cỡ cửa sổ hoặc khi sidebar thu gọn / mở rộng.
  useLayoutEffect(() => {
    const update = () => {
      setViewport({ w: window.innerWidth, h: window.innerHeight });
      setTarget(measureTarget(step.href));
    };
    if (step.href) document.querySelector(`[data-tour="${step.href}"]`)?.scrollIntoView({ block: "nearest" });
    update();
    const settle = window.setTimeout(update, 250); // sau hiệu ứng sidebar (200 ms)
    window.addEventListener("resize", update);
    const el = step.href ? document.querySelector(`[data-tour="${step.href}"]`) : null;
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    if (el) {
      ro?.observe(el);
      const container = el.closest("[data-slot='sidebar-container']");
      if (container) ro?.observe(container);
    }
    return () => {
      window.clearTimeout(settle);
      window.removeEventListener("resize", update);
      ro?.disconnect();
    };
  }, [step.href]);

  useLayoutEffect(() => {
    if (cardRef.current) setCardH(cardRef.current.offsetHeight);
  }, [stage, target]);

  // Focus vào nút chính mỗi bước; giữ focus trong card.
  useEffect(() => {
    primaryRef.current?.focus();
  }, [stage]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        goNext();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        goBack();
      } else if (e.key === "Tab" && cardRef.current) {
        const items = [...cardRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
        if (items.length === 0) return;
        const first = items[0];
        const last = items[items.length - 1];
        const active = document.activeElement;
        if (!cardRef.current.contains(active)) {
          e.preventDefault();
          first.focus();
        } else if (e.shiftKey && active === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && active === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    const onFocusIn = (e: FocusEvent) => {
      if (cardRef.current && e.target instanceof Node && !cardRef.current.contains(e.target)) primaryRef.current?.focus();
    };
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("focusin", onFocusIn);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("focusin", onFocusIn);
    };
  }, [onClose, goNext, goBack]);

  // Card cạnh mục được làm nổi (desktop); còn lại nằm giữa màn hình.
  const anchored = !welcome && target !== null && viewport.w >= DESKTOP_MIN;
  const cardStyle = anchored
    ? {
        left: Math.min(target.left + target.width + GAP, viewport.w - CARD_WIDTH - MARGIN),
        top: Math.max(MARGIN, Math.min(target.top + target.height / 2 - cardH / 2, viewport.h - cardH - MARGIN)),
      }
    : undefined;

  return createPortal(
    <div className="fixed inset-0 z-[100]" data-tour-overlay>
      {/* Lớp chặn thao tác bên dưới; có vùng sáng thì lớp tối là bóng của vùng sáng. */}
      <div className={cn("absolute inset-0", !(anchored && target) && "bg-black/55")} aria-hidden />
      {anchored && target ? (
        <div
          aria-hidden
          className="pointer-events-none absolute rounded-xl shadow-[0_0_0_9999px_rgb(0_0_0/0.55)] outline-2 outline-primary/60 transition-all duration-200 motion-reduce:transition-none"
          style={{ left: target.left - 4, top: target.top - 4, width: target.width + 8, height: target.height + 8 }}
        />
      ) : null}

      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
        className={cn(
          "absolute rounded-2xl bg-popover p-5 text-popover-foreground shadow-2xl ring-1 ring-foreground/10 motion-safe:animate-in motion-safe:fade-in-0 motion-safe:zoom-in-95",
          welcome ? "top-1/2 left-1/2 w-[min(92vw,40rem)] -translate-x-1/2 -translate-y-1/2 p-8" : "w-[min(92vw,24rem)]",
          !welcome && !anchored && "top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2",
        )}
        style={cardStyle}
      >
        {welcome ? (
          <>
            <Button variant="ghost" size="icon-sm" className="absolute top-3 right-3 text-muted-foreground" onClick={onClose} aria-label="Đóng hướng dẫn">
              <XIcon aria-hidden />
            </Button>
            <TourArtwork art={step.art} className="bg-linear-to-b from-primary/5 to-transparent" />
            <div className="mt-6 text-center">
              <p className="text-base text-muted-foreground">
                Chào <span className="font-semibold text-primary">{name}</span>,
              </p>
              <h2 id={titleId} className="mt-1 text-xl font-bold text-balance">
                {step.title}
              </h2>
              <p id={descId} className="mx-auto mt-2 max-w-md text-sm text-pretty text-muted-foreground">
                {step.description}
              </p>
            </div>
            <div className="mt-7 flex flex-col items-center gap-2">
              <Button ref={primaryRef} size="lg" className="h-10 px-8 text-sm" onClick={goNext}>
                Bắt đầu khám phá
              </Button>
              <Button variant="link" size="sm" className="text-muted-foreground" onClick={onClose}>
                Bỏ qua
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className="flex items-center justify-between">
              <ol className="flex items-center gap-1.5" aria-label={`Bước ${index + 1} trên ${TOUR_LENGTH}`}>
                {TOUR_STEPS.map((s, i) => (
                  <li
                    key={s.title}
                    aria-current={i === index ? "step" : undefined}
                    className={cn("h-1.5 rounded-full transition-all motion-reduce:transition-none", i === index ? "w-6 bg-primary" : "w-1.5 bg-muted-foreground/25")}
                  />
                ))}
              </ol>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-muted-foreground" aria-hidden>
                  Bước {index + 1} / {TOUR_LENGTH}
                </span>
                <Button variant="ghost" size="icon-sm" className="-mr-1 text-muted-foreground" onClick={onClose} aria-label="Đóng hướng dẫn">
                  <XIcon aria-hidden />
                </Button>
              </div>
            </div>
            <TourArtwork art={step.art} className="mt-4" />
            {step.kicker ? <p className="mt-4 font-mono text-xs font-semibold tracking-wide text-primary uppercase">{step.kicker}</p> : null}
            <h2 id={titleId} className={cn("text-base font-semibold", step.kicker ? "mt-1" : "mt-4")}>
              {step.title}
            </h2>
            <p id={descId} className="mt-1.5 text-sm text-pretty text-muted-foreground">
              {step.description}
            </p>
            {step.note ? (
              <p className="mt-3 flex gap-2 rounded-lg border border-border bg-muted/50 p-3 text-xs text-muted-foreground">
                <InfoIcon className="mt-px size-3.5 shrink-0 text-primary" aria-hidden />
                <span>
                  <span className="font-semibold text-foreground">Lưu ý:</span> {step.note}
                </span>
              </p>
            ) : null}
            <div className="mt-5 flex items-center gap-2">
              <Button variant="link" size="sm" className="mr-auto px-0 text-sm font-semibold" onClick={onClose}>
                Bỏ qua
              </Button>
              <Button variant="ghost" size="lg" className="font-semibold" onClick={goBack}>
                Quay lại
              </Button>
              <Button ref={primaryRef} size="lg" className="px-4 font-semibold" onClick={goNext}>
                {primaryLabel(index)}
                {isLastStep(index) ? <ArrowRightIcon data-icon="inline-end" aria-hidden /> : null}
              </Button>
            </div>
            <p className="mt-3 text-center font-mono text-[11px] text-muted-foreground" aria-hidden>
              Dùng phím ← → hoặc Esc
            </p>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
