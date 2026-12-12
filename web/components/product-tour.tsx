"use client";

// Hệ thống tour hướng dẫn (G5-39 + mở rộng toàn app và các trang chi tiết):
// - Tour chính ("main"): tự mở một lần sau khi đăng nhập, giới thiệu đầy đủ các mục sidebar (ẩn bước theo vai trò).
// - Tour theo trang (xem lib/tour.ts; Tổng quan, Trợ lý AI và Cài đặt không có): chỉ tự mở lần đầu khi user vào đúng trang đó và
//   dữ liệu đã tải xong. Trang chi tiết incident có một tour cho mỗi chế độ xem; trang báo tour đang dùng qua usePageTour.
// - Bàn phím: Esc đóng, mũi tên trái / phải chuyển bước, Tab xoay vòng trong card (focus trap), trả focus về chỗ cũ khi đóng.
// - Vùng sáng tìm phần tử bằng `data-tour="<target>"`; khi phần tử ẩn (mobile hoặc khác chế độ xem) thì card nằm giữa màn hình.
import {
  ArrowRightIcon,
  BellRingIcon,
  BookOpenIcon,
  ChartColumnIcon,
  CircleDollarSignIcon,
  ClipboardListIcon,
  CrosshairIcon,
  DownloadIcon,
  FunnelIcon,
  FlaskConicalIcon,
  GaugeIcon,
  LayersIcon,
  MessageSquareIcon,
  RotateCcwIcon,
  SearchIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserCheckIcon,
  XIcon,
  ZapIcon,
  type LucideIcon,
} from "lucide-react";
import { usePathname } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { NAV, visibleFor } from "@/components/app-nav";
import { TourArtwork } from "@/components/tour-illustrations";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import {
  availableSteps,
  computeCardPosition,
  hasSeenTour,
  isLastStep,
  markTourSeen,
  nextIndex,
  pageToursForPath,
  prevIndex,
  primaryLabel,
  resetAllTours,
  tourFitsPage,
  TOURS,
  type PageTourId,
  type TourBox,
  type TourConfig,
  type TourFeatureIcon,
  type TourId,
  type TourStep,
} from "@/lib/tour";
import { cn } from "@/lib/utils";

interface TourContextValue {
  /** Mở một tour từ màn lời chào (mặc định là tour chính toàn app). */
  start: (tourId?: TourId) => void;
  /** Đặt lại toàn bộ trạng thái đã xem (tour chính + các trang chi tiết) rồi mở lại tour chính. */
  restartAll: () => void;
  /** Trang chi tiết báo đã dựng xong nội dung để tự mở tour trang đó một lần. */
  registerPageReady: (tourId: PageTourId) => () => void;
}

const TourContext = createContext<TourContextValue>({
  start: () => {},
  restartAll: () => {},
  registerPageReady: () => () => {},
});

export const useProductTour = () => useContext(TourContext);

/**
 * Trang có tour riêng gọi hook này khi dữ liệu chính đã tải xong.
 * Tour chỉ tự mở lần đầu cho từng user và không bao giờ đè lên tour chính đang chạy.
 */
export function usePageTour(tourId: PageTourId, ready: boolean): void {
  const { registerPageReady } = useProductTour();
  useEffect(() => {
    if (!ready) return;
    return registerPageReady(tourId);
  }, [tourId, ready, registerPageReady]);
}

const FEATURE_ICONS: Record<TourFeatureIcon, LucideIcon> = {
  bell: BellRingIcon,
  crosshair: CrosshairIcon,
  zap: ZapIcon,
  userCheck: UserCheckIcon,
  sparkles: SparklesIcon,
  message: MessageSquareIcon,
  dollar: CircleDollarSignIcon,
  layers: LayersIcon,
  gauge: GaugeIcon,
  shield: ShieldCheckIcon,
  flask: FlaskConicalIcon,
  rotate: RotateCcwIcon,
  clipboard: ClipboardListIcon,
  search: SearchIcon,
  filter: FunnelIcon,
  download: DownloadIcon,
  book: BookOpenIcon,
  chart: ChartColumnIcon,
};

const AUTO_OPEN_DELAY_MS = 800;
const CARD_WIDTH = 384; // 24rem
const DESKTOP_MIN = 768;
const FOCUSABLE = "button:not([disabled]), a[href], [tabindex]:not([tabindex='-1'])";

function getStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** Hộp của phần tử đang được làm nổi, cắt gọn vào khung nhìn; null nếu không có, đang ẩn hoặc ngoài màn hình. */
function measureTarget(target: string | null, vw: number, vh: number): TourBox | null {
  if (!target) return null;
  const el = document.querySelector<HTMLElement>(`[data-tour="${target}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width === 0 || r.height === 0) return null;
  const left = Math.max(4, r.left);
  const top = Math.max(4, r.top);
  const right = Math.min(vw - 4, r.right);
  const bottom = Math.min(vh - 4, r.bottom);
  if (right - left <= 8 || bottom - top <= 8) return null;
  return { left, top, width: right - left, height: bottom - top };
}

export function ProductTourProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const pathname = usePathname();
  const username = user?.username ?? null;
  // Tour đang mở + bước hiện tại (0 = lời chào, 1..N = các bước); null = đóng.
  const [active, setActive] = useState<{ tourId: TourId; stage: number } | null>(null);
  const [readyPages, setReadyPages] = useState<Partial<Record<PageTourId, number>>>({});
  const returnFocus = useRef<HTMLElement | null>(null);
  // Tour trang đang dùng: thuộc đường dẫn hiện tại VÀ được trang báo qua usePageTour (incident: đúng chế độ xem đang mở).
  const currentPageTour = pageToursForPath(pathname).find((id) => (readyPages[id] ?? 0) > 0) ?? null;

  const open = useCallback((tourId: TourId = "main") => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setActive({ tourId, stage: 0 });
  }, []);

  const close = useCallback(() => {
    setActive((prev) => {
      if (prev && username) markTourSeen(getStorage(), username, prev.tourId);
      return null;
    });
    const el = returnFocus.current;
    returnFocus.current = null;
    if (el && document.contains(el)) el.focus();
  }, [username]);

  const restartAll = useCallback(() => {
    if (username) resetAllTours(getStorage(), username);
    open("main");
  }, [username, open]);

  const registerPageReady = useCallback((tourId: PageTourId) => {
    setReadyPages((prev) => ({ ...prev, [tourId]: (prev[tourId] ?? 0) + 1 }));
    return () => {
      setReadyPages((prev) => {
        const nextCount = (prev[tourId] ?? 1) - 1;
        if (nextCount <= 0) {
          const copy = { ...prev };
          delete copy[tourId];
          return copy;
        }
        return { ...prev, [tourId]: nextCount };
      });
    };
  }, []);

  const fits = active ? tourFitsPage(active.tourId, pathname, currentPageTour) : true;

  // Nếu người dùng chuyển sang trang khác (hoặc đổi chế độ xem incident) trong lúc tour theo trang đang mở thì tự đóng
  // (không đánh dấu đã xem).
  useEffect(() => {
    if (fits) return;
    const t = window.setTimeout(() => setActive(null), 0);
    return () => window.clearTimeout(t);
  }, [fits]);

  // Tự mở tour chính lần đầu sau đăng nhập; nếu đã xem tour chính và đang ở trang chuyên sâu đã tải xong thì mở tour trang đó.
  useEffect(() => {
    if (!username || active !== null) return;
    const storage = getStorage();
    if (!hasSeenTour(storage, username, "main")) {
      const t = window.setTimeout(() => open("main"), AUTO_OPEN_DELAY_MS);
      return () => window.clearTimeout(t);
    }
    if (currentPageTour && !hasSeenTour(storage, username, currentPageTour)) {
      const t = window.setTimeout(() => open(currentPageTour), AUTO_OPEN_DELAY_MS);
      return () => window.clearTimeout(t);
    }
  }, [username, active, currentPageTour, open]);

  const visibleTour = active && fits ? active : null;

  const activeConfig = visibleTour ? TOURS[visibleTour.tourId] : null;
  const activeSteps = useMemo(() => {
    if (!activeConfig) return [];
    if (activeConfig.id !== "main") return [...activeConfig.steps];
    const visibleHrefs = new Set(NAV.filter((item) => visibleFor(item, user?.role)).map((item) => item.href));
    return availableSteps(visibleHrefs, activeConfig.steps);
  }, [activeConfig, user?.role]);

  const setStage = useCallback((stage: number) => {
    setActive((prev) => (prev ? { ...prev, stage } : null));
  }, []);

  const value = useMemo(
    () => ({ start: open, restartAll, registerPageReady }),
    [open, restartAll, registerPageReady],
  );

  return (
    <TourContext.Provider value={value}>
      {children}
      {visibleTour && activeConfig && activeSteps.length > 0 && username ? (
        <TourOverlay
          config={activeConfig}
          steps={activeSteps}
          stage={visibleTour.stage}
          setStage={setStage}
          onClose={close}
        />
      ) : null}
    </TourContext.Provider>
  );
}

function TourOverlay({
  config,
  steps,
  stage,
  setStage,
  onClose,
}: {
  config: TourConfig;
  steps: readonly TourStep[];
  stage: number;
  setStage: (n: number) => void;
  onClose: () => void;
}) {
  const total = steps.length;
  const welcome = stage === 0;
  const index = Math.min(Math.max(stage - 1, 0), total - 1);
  const step = welcome ? config.welcome : steps[index];
  const cardRef = useRef<HTMLDivElement>(null);
  const primaryRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const descId = useId();
  const [target, setTarget] = useState<TourBox | null>(null);
  const [cardSize, setCardSize] = useState({ width: CARD_WIDTH, height: 340 });
  const [viewport, setViewport] = useState({ w: 1024, h: 768 });

  const finish = onClose;
  const goNext = useCallback(() => {
    if (welcome) setStage(1);
    else if (isLastStep(index, total)) finish();
    else setStage(nextIndex(index, total) + 1);
  }, [welcome, index, total, setStage, finish]);
  const goBack = useCallback(() => {
    if (!welcome) setStage(index === 0 ? 0 : prevIndex(index) + 1);
  }, [welcome, index, setStage]);

  // Đo phần tử được làm nổi; cuộn vào tầm nhìn và đo lại khi cuộn, đổi cỡ cửa sổ hoặc sidebar đóng mở.
  useLayoutEffect(() => {
    const update = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      setViewport({ w, h });
      setTarget(measureTarget(step.target, w, h));
    };
    const el = step.target ? document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`) : null;
    if (el) {
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({
        behavior: step.href || reduced ? "auto" : "smooth",
        block: step.href ? "nearest" : "center",
        inline: "nearest",
      });
    }
    update();
    const settleA = window.setTimeout(update, 250); // sau hiệu ứng sidebar (200 ms)
    const settleB = window.setTimeout(update, 480); // sau cuộn mượt trên trang dài
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    if (el) {
      ro?.observe(el);
      const container = el.closest("[data-slot='sidebar-container']");
      if (container) ro?.observe(container);
    }
    return () => {
      window.clearTimeout(settleA);
      window.clearTimeout(settleB);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
      ro?.disconnect();
    };
  }, [step.target, step.href]);

  useLayoutEffect(() => {
    if (!cardRef.current) return;
    setCardSize({
      width: cardRef.current.offsetWidth || CARD_WIDTH,
      height: cardRef.current.offsetHeight || 340,
    });
  }, [stage, target, config.id]);

  // Focus vào nút chính mỗi bước; giữ focus trong card.
  useEffect(() => {
    primaryRef.current?.focus();
  }, [stage, config.id]);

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
        const activeEl = document.activeElement;
        if (!cardRef.current.contains(activeEl)) {
          e.preventDefault();
          first.focus();
        } else if (e.shiftKey && activeEl === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && activeEl === last) {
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

  // Card cạnh phần tử được làm nổi (desktop); còn lại nằm giữa màn hình.
  const anchored = !welcome && target !== null && viewport.w >= DESKTOP_MIN;
  const cardStyle = anchored
    ? computeCardPosition(
        target,
        cardSize,
        { width: viewport.w, height: viewport.h },
        step.placement ?? (step.href ? "right" : "auto"),
      )
    : undefined;

  return createPortal(
    <div className="fixed inset-0 z-[100]" data-tour-overlay data-tour-id={config.id}>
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
          welcome ? "top-1/2 left-1/2 max-h-[94vh] w-[min(92vw,34rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto p-6" : "w-[min(92vw,24rem)]",
          !welcome && !anchored && "top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2",
        )}
        style={cardStyle}
      >
        {welcome ? (
          <>
            <Button variant="ghost" size="icon-sm" className="absolute top-3 right-3 z-10 text-muted-foreground" onClick={onClose} aria-label="Đóng hướng dẫn">
              <XIcon aria-hidden />
            </Button>
            <TourArtwork art={step.art} className="bg-linear-to-br from-primary/10 via-primary/5 to-transparent pt-6 pb-2" />
            <div className="mt-5 text-center">
              <p className="mx-auto inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-3 py-1 text-sm font-medium text-primary">
                <SparklesIcon className="size-3.5" aria-hidden />
                {config.badge}
              </p>
              <h2 id={titleId} className="mt-3 text-2xl font-semibold text-balance">
                {step.title}
              </h2>
              <p id={descId} className="mx-auto mt-2 max-w-lg text-sm text-balance text-muted-foreground">
                {step.description}
              </p>
            </div>
            <ul className="mt-5 grid grid-cols-3 divide-x divide-border">
              {config.features.map(({ icon, label }) => {
                const Icon = FEATURE_ICONS[icon];
                return (
                  <li key={label} className="flex flex-col items-center gap-2 px-2 text-center">
                    <span className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary" aria-hidden>
                      <Icon className="size-5" />
                    </span>
                    <span className="text-xs text-pretty text-foreground">{label}</span>
                  </li>
                );
              })}
            </ul>
            <div className="mt-6 flex items-center justify-center gap-3">
              <Button ref={primaryRef} size="lg" className="h-10 px-6 text-sm font-semibold" onClick={goNext}>
                Bắt đầu khám phá
                <ArrowRightIcon data-icon="inline-end" aria-hidden />
              </Button>
              <Button variant="outline" size="lg" className="h-10 px-6 text-sm" onClick={onClose}>
                Bỏ qua
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className="flex items-center justify-between">
              <ol className="flex items-center gap-1.5" aria-label={`Bước ${index + 1} trên ${total}`}>
                {steps.map((s, i) => (
                  <li
                    key={s.title}
                    aria-current={i === index ? "step" : undefined}
                    className={cn("h-1.5 rounded-full transition-all motion-reduce:transition-none", i === index ? "w-6 bg-primary" : "w-1.5 bg-muted-foreground/25")}
                  />
                ))}
              </ol>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-muted-foreground" aria-hidden>
                  Bước {index + 1} / {total}
                </span>
                <Button variant="ghost" size="icon-sm" className="-mr-1 text-muted-foreground" onClick={onClose} aria-label="Đóng hướng dẫn">
                  <XIcon aria-hidden />
                </Button>
              </div>
            </div>
            <TourArtwork art={step.art} className="mt-4" />
            <h2 id={titleId} className="mt-4 text-base font-semibold">
              {step.title}
            </h2>
            <p id={descId} className="mt-1.5 text-sm text-pretty text-muted-foreground">
              {step.description}
            </p>
            <div className="mt-5 flex items-center gap-2">
              <Button variant="link" size="sm" className="mr-auto px-0 text-sm font-semibold" onClick={onClose}>
                Bỏ qua
              </Button>
              <Button variant="ghost" size="lg" className="font-semibold" onClick={goBack}>
                Quay lại
              </Button>
              <Button ref={primaryRef} size="lg" className="px-4 font-semibold" onClick={goNext}>
                {primaryLabel(index, total, config.finishLabel)}
                {isLastStep(index, total) ? <ArrowRightIcon data-icon="inline-end" aria-hidden /> : null}
              </Button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
