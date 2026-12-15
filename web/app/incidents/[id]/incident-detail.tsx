"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id}: tải lại ngay khi WebSocket báo thay đổi; poll dự phòng 3 s (đang chạy) / 15 s (yên),
// 30 s khi có WebSocket; dừng khi Pause (lib/live-updates.tsx). NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục (G5-22, G5-33): trang cuộn dọc, một cột, hai chế độ xem (giữ trên URL, detail-view.ts):
//   [Tiêu đề + badge + meta + Incident Commander (G5-21) | làm mới]
//   [Công tắc: NicoSight | Chi tiết kỹ thuật]
//   NicoSight (mặc định, progress-panel.tsx): tiến trình 5 bước | card theo bước (kết luận + đề xuất + Duyệt / đang
//     chạy / đã xử lý); ô hỏi nhanh dính đáy màn hình.
//   Chi tiết kỹ thuật (?view=tech&tab=…): Tabs Tổng quan · Đề xuất · Top-5 & đã loại · Phân tích AI · Quá trình chẩn đoán · Alert · Bằng chứng ·
//     Nguồn tham khảo · Dòng thời gian · Post-mortem.
// Trợ lý AI dùng chung cho cả hai chế độ xem, mặc định mở dạng nổi và có thể ghim vào cột bên phải.
import {
  ActivityIcon,
  ArrowLeftIcon,
  BellIcon,
  ClipboardListIcon,
  CompassIcon,
  FileSearchIcon,
  HistoryIcon,
  LayoutDashboardIcon,
  LibraryIcon,
  ListOrderedIcon,
  RefreshCwIcon,
  RouteIcon,
  SearchXIcon,
  SparklesIcon,
  WrenchIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  useCallback,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  useSyncExternalStore,
  type CSSProperties,
  type ReactNode,
} from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, dateTimeTitle, formatShortDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
import { RobotButton } from "@/components/chat-robot/robot-button";
import { HEADER_ACTION_HOVER } from "@/components/page-header";
import { usePageTour, useProductTour } from "@/components/product-tour";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { ErrorBanner, errorMessage, ErrorState } from "@/components/states/error-state";
import { DetailPageSkeleton } from "@/components/states/page-skeleton";
import { Card } from "@/components/ui/card";
import { useSidebar } from "@/components/ui/sidebar";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import { incidentTourForView } from "@/lib/tour";
import type { IncidentContext, IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { ActivityPanel } from "./activity-panel";
import { CitationsPanel } from "./citations-panel";
import { CommanderControl } from "./commander-control";
import { AlertsTable, EvidenceGrid, SectionTitle, TimelineList } from "./evidence-cards";
import { EvidenceNavProvider } from "./evidence-ref";
import { detailQuery, parseDetailLocation, type DetailLocation, type DetailView } from "./detail-view";
import { contextVersion, useIncidentContext, useIncidentDetail } from "./hooks";
import { IncidentChat } from "./incident-chat";
import { setMockActor } from "./mock-backend";
import { evidenceAnchor } from "./overview";
import { OverviewPanel, type DetailTab } from "./overview-panel";
import { ChatResizeHandle, useChatWidth } from "./chat-resize";
import { PostMortemPanel } from "./postmortem-panel";
import { ProgressOverview, QuickAsk } from "./progress-panel";
import { ProposalSection } from "./proposal-panel";
import { RcaAnalysis } from "./rca-panel";
import { incidentWindowStart } from "./readable";
import { SuspectsPanel } from "./suspects-panel";
import { TracePanel } from "./trace-panel";

/** Khung trang chi tiết. */
const PAGE =
  // gap-6 / lg:p-8 = khoảng cách của Tổng quan, Incidents, Chaos (space-y-6, lg:p-8): 32px từ thanh phân cách tới
  // tiêu đề, 24px giữa các khu vực. Trang cuộn bình thường (không còn ép vừa một màn hình).
  "flex flex-1 flex-col gap-6 p-4 md:p-6 lg:p-8";

function BackLink() {
  return (
    <Link
      href="/incidents"
      aria-label="Về danh sách incident"
      className={cn(buttonVariants({ variant: "outline", size: "icon" }), "shrink-0 bg-card")}
    >
      <ArrowLeftIcon aria-hidden />
    </Link>
  );
}

function upsertProposal(list: Proposal[], p: Proposal): Proposal[] {
  return list.some((x) => x.id === p.id) ? list.map((x) => (x.id === p.id ? p : x)) : [p, ...list];
}

/** Nút chính của trang lỗi / 404: về danh sách incident. */
function BackToIncidents() {
  return (
    <Link href="/incidents" className={buttonVariants({ variant: "outline" })}>
      <ArrowLeftIcon aria-hidden />
      Về danh sách incident
    </Link>
  );
}

/** 404 (spec F7): trang không tìm thấy + nút về danh sách; tiêu đề tab đổi theo (metadata server chỉ biết id). */
function IncidentNotFound({ id }: { id: string }) {
  useEffect(() => {
    const previous = document.title;
    document.title = "Không tìm thấy incident · ITOPS-03";
    return () => {
      document.title = previous;
    };
  }, []);
  return (
    <main className={PAGE}>
      <ErrorState
        icon={SearchXIcon}
        title="Không tìm thấy incident"
        description={
          <>
            Không có incident <span className="font-mono">{id}</span>. Có thể mã bị gõ sai hoặc incident không còn trong hệ thống.
          </>
        }
        action={<BackToIncidents />}
      />
    </main>
  );
}

function Header({
  incident,
  updatedAt,
  loading,
  fetching,
  pollMs,
  onRefresh,
  onCommanderChange,
  onOpenTour,
}: {
  incident: IncidentDetail;
  onCommanderChange: () => void;
  onOpenTour: () => void;
  updatedAt: Date | null;
  loading: boolean;
  fetching: boolean;
  pollMs: number | null;
  onRefresh: () => void;
}) {
  const summary = incidentSummary(incident);
  // G5-36: header gọn 2 dòng, mỗi dòng trái / phải:
  //   [←] mã · SEV · trạng thái [hướng dẫn] ………… IC: <người> [Nhận xử lý]
  //       alert · giờ · số alert …………………… ● trạng thái cập nhật · giờ cập nhật [↻]
  // Màn hẹp: phần bên phải rớt xuống dưới phần bên trái của cùng dòng.
  return (
    <div className="flex shrink-0 items-start gap-3">
      <BackLink />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div className={cn("flex flex-wrap items-center gap-2", HEADER_ACTION_HOVER)}>
            <h1 className="font-mono text-xl font-semibold tracking-tight md:text-2xl">
              <span className="sr-only">Incident </span>
              {incident.id}
            </h1>
            <SeverityBadge severity={incident.severity} />
            <StatusBadge status={incident.status} needsHuman={needsHumanAction(incident)} />
            {/* Hướng dẫn cạnh tiêu đề (như nút trợ giúp của trang), cao bằng badge SEV / trạng thái (24px), tách khỏi cụm IC / Làm mới. */}
            <Button
              variant="outline"
              size="icon-sm"
              className="size-6 bg-card text-muted-foreground"
              onClick={onOpenTour}
              aria-label="Xem hướng dẫn trang này"
              title="Xem hướng dẫn trang này"
            >
              <CompassIcon className="size-3.5" aria-hidden />
            </Button>
          </div>
          {/* G5-21: Incident Commander — một người chịu trách nhiệm, chỉ IC gửi duyệt đề xuất. */}
          <div className="ml-auto" data-tour="incident-commander">
            <CommanderControl incident={incident} onChanged={onCommanderChange} />
          </div>
        </div>
        <div className="mt-(--title-gap) flex flex-wrap items-center gap-x-3 gap-y-1">
          {/* "ServiceLatencyHigh · 20 Th11, 09:30 · 1 alert" (không giây, không nguồn alert). */}
          <p className="min-w-0 truncate text-sm text-muted-foreground">
            {summary ? <span className="font-medium text-foreground">{summary}</span> : null}
            {summary ? " · " : null}
            <span title={`Thời điểm phát hiện: ${dateTimeTitle(incident.opened_at) ?? "—"}`}>{formatShortDateTime(incident.opened_at)}</span>
            {" · "}
            {alertCountLabel(incident.alert_ids.length)}
          </p>
          {/* Trạng thái dữ liệu: cùng cỡ chữ với dòng mô tả của các trang khác (PageHeader, text-sm); nút làm mới nhỏ ngay cạnh. */}
          <div className="ml-auto flex items-center gap-1.5">
            <MetaLine className="text-sm text-muted-foreground">
              <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
            </MetaLine>
            <Button variant="ghost" size="icon-sm" onClick={onRefresh} aria-label="Làm mới" title="Làm mới" disabled={loading}>
              <RefreshCwIcon className={cn(fetching && !loading && "animate-spin")} aria-hidden />
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

function TabCount({ n }: { n: number }) {
  return (
    <Badge
      variant="secondary"
      className="h-4.5 min-w-4.5 bg-background px-1.5 text-xs tabular-nums in-data-active:bg-active-foreground/20 in-data-active:text-active-foreground"
    >
      {n}
    </Badge>
  );
}

/**
 * Tab dạng viên giống Kho tri thức, rộng bằng card bên dưới; chỗ thừa chia đều vào các tab. Theo bề rộng khung
 * (container): đủ rộng (≥ 90rem) 10 tab một hàng · vừa (≥ 56rem) lưới 5 cột × 2 hàng · hẹp hơn tự xuống hàng, mỗi
 * hàng vẫn lấp đầy. Không cuộn ngang.
 */
const TAB_LIST =
  "flex w-full flex-wrap justify-normal gap-1 group-data-horizontal/tabs:h-auto @4xl:grid @4xl:grid-cols-[repeat(5,auto)] @[90rem]:flex @[90rem]:flex-nowrap";
const TAB_TRIGGER = "h-6.5 flex-auto px-3";

/**
 * Khu vực Tabs: CAO THEO NỘI DUNG — không cuộn bên trong, trang cuộn bình thường nên nội dung bên dưới luôn tới được.
 * `@container`: bố cục bên trong tab theo bề rộng card (cột chính hẹp hơn khi có cột Đề xuất bên phải), không theo màn hình.
 */
function DetailTabs({
  incident,
  tab,
  onTab,
  ctx,
  ctxError,
  ctxLoading,
  onProposalChange,
  onRefresh,
  className,
}: {
  incident: IncidentDetail;
  tab: DetailTab;
  onTab: (t: DetailTab) => void;
  ctx: IncidentContext | null;
  ctxError: ApiError | null;
  ctxLoading: boolean;
  onProposalChange: (p: Proposal) => void;
  onRefresh: () => void;
  className?: string;
}) {
  const evidence = incident.rca?.evidence ?? [];
  const citations = incident.rca?.citations ?? [];
  const panel = "min-w-0";
  return (
    <Tabs value={tab} onValueChange={(v) => onTab(v as DetailTab)} className={cn("gap-4", className)}>
      {/* Thanh tab đứng ngoài card (như Kho tri thức) và dính dưới header khi cuộn. sticky thay cho fixed: vẫn giữ chỗ
          trong trang nên không đè nội dung. Màn hẹp thanh cao nhiều hàng nên không dính, tránh che mất màn hình. */}
      <div className="@container z-20 -my-2 bg-background py-2 md:sticky md:top-(--app-header-height)">
        <TabsList className={TAB_LIST} data-tour="incident-tech-tabs">
          <TabsTrigger value="overview" className={TAB_TRIGGER} data-tour="incident-tab-overview">
            <LayoutDashboardIcon aria-hidden />
            Tổng quan
          </TabsTrigger>
          <TabsTrigger value="proposals" className={TAB_TRIGGER} data-tour="incident-tab-proposals">
            <WrenchIcon aria-hidden />
            Đề xuất <TabCount n={incident.proposals.length} />
          </TabsTrigger>
          <TabsTrigger value="suspects" className={TAB_TRIGGER} data-tour="incident-tab-suspects">
            <ListOrderedIcon aria-hidden />
            Top-5 & đã loại
          </TabsTrigger>
          <TabsTrigger value="analysis" className={TAB_TRIGGER} data-tour="incident-tab-analysis">
            <SparklesIcon aria-hidden />
            Phân tích AI
          </TabsTrigger>
          <TabsTrigger value="trace" className={TAB_TRIGGER} data-tour="incident-tab-trace">
            <RouteIcon aria-hidden />
            Quá trình chẩn đoán
          </TabsTrigger>
          <TabsTrigger value="alerts" className={TAB_TRIGGER} data-tour="incident-tab-alerts">
            <BellIcon aria-hidden />
            Alert <TabCount n={incident.alerts.length} />
          </TabsTrigger>
          <TabsTrigger value="evidence" className={TAB_TRIGGER} data-tour="incident-tab-evidence">
            <FileSearchIcon aria-hidden />
            Bằng chứng <TabCount n={evidence.length} />
          </TabsTrigger>
          <TabsTrigger value="sources" className={TAB_TRIGGER} data-tour="incident-tab-sources">
            <LibraryIcon aria-hidden />
            Nguồn tham khảo <TabCount n={citations.length} />
          </TabsTrigger>
          <TabsTrigger value="timeline" className={TAB_TRIGGER} data-tour="incident-tab-timeline">
            <HistoryIcon aria-hidden />
            Dòng thời gian <TabCount n={incident.timeline.length} />
          </TabsTrigger>
          <TabsTrigger value="postmortem" className={TAB_TRIGGER} data-tour="incident-tab-postmortem">
            <ClipboardListIcon aria-hidden />
            Post-mortem
          </TabsTrigger>
        </TabsList>
      </div>
      <Card className="@container gap-0 py-0">
        <TabsContent value="overview" className={panel}>
          <OverviewPanel
            incident={incident}
            ctx={ctx}
            ctxError={ctxError}
            ctxLoading={ctxLoading}
            onTab={onTab}
          />
        </TabsContent>
        {/* Card Đề xuất đầy đủ: lệnh, dry-run, phạm vi ảnh hưởng, hoàn tác, đề xuất trước, tự tạo đề xuất. Deep link
            #proposal-{id} mở tab này (detail-view.ts) và card tự cuộn tới đề xuất. */}
        <TabsContent value="proposals" className={cn(panel, "p-4")}>
          <ProposalSection incident={incident} onProposalChange={onProposalChange} onRefresh={onRefresh} />
        </TabsContent>
        <TabsContent value="suspects" className={panel}>
          <SuspectsPanel incident={incident} />
        </TabsContent>
        <TabsContent value="analysis" className={panel}>
          <RcaAnalysis incident={incident} />
        </TabsContent>
        <TabsContent value="trace" className={panel}>
          <TracePanel incident={incident} onTab={onTab} />
        </TabsContent>
        <TabsContent value="alerts" className={panel}>
          <AlertsTable alerts={incident.alerts} />
        </TabsContent>
        <TabsContent value="evidence" className={panel}>
          <EvidenceGrid
            evidence={evidence}
            ruledOut={incident.rca?.ruled_out ?? []}
            changes={incident.rca?.changes ?? []}
            windowStart={incidentWindowStart(incident, ctx)}
          />
        </TabsContent>
        <TabsContent value="sources" className={panel}>
          <CitationsPanel incident={incident} />
        </TabsContent>
        {/* Dòng thời gian gồm cả Hoạt động (trước là tab riêng): diễn biến sự cố ở trên, ai đã làm gì ở dưới. */}
        <TabsContent value="timeline" className={panel}>
          <TimelineList incident={incident} />
          <section className="border-t p-4">
            <SectionTitle icon={ActivityIcon} hint="Ai đã xem, gửi duyệt, duyệt hoặc từ chối">Hoạt động</SectionTitle>
            <div className="overflow-hidden rounded-lg border">
              <ActivityPanel incidentId={incident.id} />
            </div>
          </section>
        </TabsContent>
        <TabsContent value="postmortem" className={panel}>
          <PostMortemPanel incident={incident} onRefresh={onRefresh} />
        </TabsContent>
      </Card>
    </Tabs>
  );
}

/**
 * Công tắc hai chế độ (G5-33): NicoSight (theo dõi + quyết định) · Chi tiết kỹ thuật (điều tra). Dạng nút bật / tắt
 * (aria-pressed) như Kho tri thức; chế độ lưu trên URL.
 */
function ViewSwitch({ view, onView }: { view: DetailView; onView: (v: DetailView) => void }) {
  const item = (v: DetailView, icon: ReactNode, label: string) => (
    <button
      type="button"
      aria-pressed={view === v}
      onClick={() => onView(v)}
      className={cn(
        "inline-flex h-8 flex-1 cursor-pointer items-center justify-center gap-2 rounded-md px-4 text-sm font-medium whitespace-nowrap transition-colors sm:flex-none",
        "focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none [&_svg]:size-4",
        view === v ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {label}
    </button>
  );
  return (
    <div id="che-do" data-tour="incident-view-switch" role="group" aria-label="Chế độ xem" className="flex scroll-mt-(--app-header-height) rounded-lg bg-muted p-1 sm:w-fit">
      {item("nico", <SparklesIcon aria-hidden />, "NicoSight")}
      {item("tech", <WrenchIcon aria-hidden />, "Chi tiết kỹ thuật")}
    </div>
  );
}

const HIGHLIGHT = ["ring-2", "ring-primary", "ring-offset-2"];

const CHAT_SIDE_BY_SIDE = "(min-width: 1024px)";
const CHAT_LAYOUT_KEY = "itops.incident-chat.layout";

function subscribeChatWidth(onChange: () => void) {
  const media = window.matchMedia(CHAT_SIDE_BY_SIDE);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

/** Cuộn tới bằng chứng `id` và tô sáng 2 s. Trả false nếu phần tử chưa có trên trang (tab khác đang mở). */
function focusEvidence(id: string): boolean {
  const el = document.getElementById(evidenceAnchor(id));
  if (!el) return false;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add(...HIGHLIGHT);
  setTimeout(() => el.classList.remove(...HIGHLIGHT), 2000);
  return true;
}

/** Thử lại tới khi card có trên trang: đổi tab / đổi chế độ xem đi qua router nên thời gian dựng không cố định. */
function focusEvidenceSoon(id: string, triesLeft = 15) {
  if (focusEvidence(id) || triesLeft <= 0) return;
  setTimeout(() => focusEvidenceSoon(id, triesLeft - 1), 100);
}

export function IncidentDetailView({ id }: { id: string }) {
  const { user } = useAuth();
  const { start: startTour } = useProductTour();
  const { open: sidebarOpen, setOpen: setSidebarOpen } = useSidebar();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh, mutate } = useIncidentDetail(id);
  const context = useIncidentContext(id, contextVersion(data));
  // Chế độ + tab đọc từ URL (gửi link được); hash chỉ dùng cho link cũ #proposal-{id}, đọc sau khi mount.
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [hash, setHash] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setHash(window.location.hash), 0);
    return () => clearTimeout(t);
  }, []);
  const { view, tab } = parseDetailLocation(params, hash);
  // Mỗi chế độ xem một tour riêng: tự mở lần đầu và nút hướng dẫn đều theo chế độ đang mở.
  const pageTour = incidentTourForView(view);
  usePageTour(pageTour, Boolean(data));
  const go = useCallback(
    (loc: DetailLocation) => {
      setHash("");
      router.replace(`${pathname}${detailQuery(params, loc)}`, { scroll: false });
    },
    [router, pathname, params],
  );
  const setTab = useCallback((t: DetailTab) => go({ view: "tech", tab: t }), [go]);
  const setView = useCallback((v: DetailView) => go({ view: v, tab }), [go, tab]);
  // Trợ lý AI mặc định đóng. `chatUsed`: chỉ dựng khung chat từ lần mở đầu, sau đó giữ lại (ẩn) để đóng / mở không mất
  // câu đang gõ hay câu trả lời đang chạy.
  const [chatOpen, setChatOpen] = useState(false);
  const [chatUsed, setChatUsed] = useState(false);
  const [chatExpanded, setChatExpanded] = useState(false);
  const [dockPreference, setDockPreference] = useState<boolean | null>(null);
  const canDock = useSyncExternalStore(
    subscribeChatWidth,
    () => window.matchMedia(CHAT_SIDE_BY_SIDE).matches,
    () => false,
  );
  const docked = canDock && dockPreference === true;
  const chatWidth = useChatWidth(); // bề rộng khi ghim, kéo ở mép trái (chat-resize.tsx)
  const dockOpen = chatOpen && docked;
  const [chatQuestion, setChatQuestion] = useState<{ id: number; text: string } | null>(null);
  const chatRef = useRef<HTMLDivElement>(null);
  const chatButtonRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        const saved = window.localStorage.getItem(CHAT_LAYOUT_KEY) === "docked";
        setDockPreference((current) => current ?? saved);
      } catch {
        // localStorage bị chặn: dùng lựa chọn trong trang hiện tại.
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);
  const collapseSidebar = useEffectEvent(() => {
    if (sidebarOpen) setSidebarOpen(false);
  });
  useEffect(() => {
    if (dockOpen) collapseSidebar();
  }, [dockOpen]);

  const toggleDock = () => {
    const next = !docked;
    setDockPreference(next);
    setChatExpanded(false);
    try {
      window.localStorage.setItem(CHAT_LAYOUT_KEY, next ? "docked" : "drawer");
    } catch {
      // Chế độ vẫn đổi nếu trình duyệt chặn lưu.
    }
  };
  // Mở chat thì đưa con trỏ vào ô nhập (effect chạy sau khi khung đã dựng và đã hiện, không cần hẹn giờ).
  useEffect(() => {
    if (chatOpen) chatRef.current?.querySelector<HTMLTextAreaElement>("#incident-chat-ask")?.focus({ preventScroll: true });
  }, [chatOpen]);
  const openChat = () => {
    setChatUsed(true);
    setChatOpen(true);
  };
  // Ô hỏi nhanh đầu trang (G5-33): mở khung chat và gửi câu hỏi vào cùng phiên chat của incident.
  const askChat = useCallback((text: string) => {
    setChatUsed(true);
    setChatOpen(true);
    setChatQuestion({ id: Date.now(), text });
  }, []);
  const closeChat = () => {
    setChatOpen(false);
    setChatExpanded(false);
    requestAnimationFrame(() => chatButtonRef.current?.focus({ preventScroll: true }));
  };

  // Bấm ID bằng chứng trong câu trả lời chat: cuộn tới (tab Tổng quan kỹ thuật có 3 cái mạnh nhất), không có thì sang
  // tab Bằng chứng của chế độ kỹ thuật.
  // Chip id bằng chứng ở mọi nơi khác (evidence-ref.tsx, G6-17): cùng cách, không đụng khung chat.
  const openEvidence = useCallback(
    (evidenceId: string) => {
      if (focusEvidence(evidenceId)) return;
      setTab("evidence");
      focusEvidenceSoon(evidenceId);
    },
    [setTab],
  );
  const onCite = useCallback(
    (evidenceId: string) => {
      setChatExpanded(false);
      if (!canDock) setChatOpen(false);
      openEvidence(evidenceId);
    },
    [canDock, openEvidence],
  );

  // Nút ở chế độ NicoSight (Xem bằng chứng, Phân tích AI, post-mortem…): sang chế độ kỹ thuật đúng tab, về đầu khu vực.
  const openTab = useCallback(
    (t: DetailTab) => {
      setTab(t);
      requestAnimationFrame(() => document.getElementById("che-do")?.scrollIntoView({ behavior: "smooth", block: "start" }));
    },
    [setTab],
  );

  // Mock kiểm vai trò / SoD theo user đang đăng nhập (như cookie session ở backend thật).
  useEffect(() => {
    if (USE_MOCKS) setMockActor(user);
  }, [user]);

  const onProposalChange = useCallback(
    (p: Proposal) => {
      mutate((prev) => (prev ? { ...prev, proposals: upsertProposal(prev.proposals, p) } : prev));
      refresh(); // trạng thái incident đổi theo đề xuất (awaiting_approval, executing, …) — lấy lại từ backend
    },
    [mutate, refresh],
  );

  if (!data) {
    if (loading) {
      return (
        <main className={PAGE}>
          <DetailPageSkeleton back={<BackLink />} />
        </main>
      );
    }
    if (error?.status === 404) return <IncidentNotFound id={id} />;
    return (
      <main className={PAGE}>
        <ErrorState
          title="Không tải được incident"
          description={error ? errorMessage(error) : "Lỗi không xác định"}
          error={error}
          action={
            <>
              <Button variant="outline" onClick={refresh} disabled={fetching}>
                <RefreshCwIcon className={cn(fetching && "animate-spin")} aria-hidden />
                Thử lại
              </Button>
              <BackToIncidents />
            </>
          }
        />
      </main>
    );
  }

  return (
    <EvidenceNavProvider rca={data.rca} open={openEvidence}>
      <div className="flex min-w-0 flex-1">
        <main className={cn(PAGE, "min-w-0")}>
          <Header
            incident={data}
            updatedAt={updatedAt}
            loading={loading}
            fetching={fetching}
            pollMs={pollMs}
            onRefresh={refresh}
            onCommanderChange={refresh}
            onOpenTour={() => startTour(pageTour)}
          />

          {error ? (
            <ErrorBanner
              error={error}
              what="incident"
              staleSince={updatedAt}
              hasData
              onRetry={refresh}
              retrying={fetching}
              className="shrink-0"
            />
          ) : null}

          <ViewSwitch view={view} onView={setView} />

          {view === "nico" ? (
            <ProgressOverview
              incident={data}
              ctx={context.data}
              ctxError={context.error}
              onProposalChange={onProposalChange}
              onTab={openTab}
              quickAskHidden={chatOpen}
              quickAsk={
                <QuickAsk onAsk={askChat} onOpenChat={openChat} chatOpen={chatOpen} chatButtonRef={chatButtonRef} />
              }
            />
          ) : (
            <DetailTabs
              incident={data}
              tab={tab}
              onTab={setTab}
              ctx={context.data}
              ctxError={context.error}
              ctxLoading={context.loading}
              onProposalChange={onProposalChange}
              onRefresh={refresh}
            />
          )}

          {/* Ô hỏi nhanh (chế độ NicoSight) nằm trong ProgressOverview, thẳng cột nội dung bên phải. Chế độ này không có
              nút nổi "Hỏi trợ lý AI" (ô hỏi nhanh có nút mở khung chat); khung chat mở thì ô hạ xuống (G5-36). */}
        </main>

        {/* Chế độ Chi tiết kỹ thuật: robot trợ lý (cùng robot nổi toàn app) mở khung chat của incident bên phải. */}
        {view === "tech" ? (
          <RobotButton
            ref={chatButtonRef}
            data-tour="incident-ask"
            open={chatOpen}
            label="Hỏi Trợ lý AI về incident này"
            onClick={openChat}
            className="z-30"
          />
        ) : null}
        <div
          ref={chatRef}
          inert={!chatOpen}
          // contains: bỏ qua Escape từ hộp thoại render qua portal (xác nhận xoá lịch sử).
          onKeyDown={(e) => e.key === "Escape" && e.currentTarget.contains(e.target as Node) && closeChat()}
          style={docked && chatWidth.width !== null ? ({ "--incident-chat-width": `${chatWidth.width}px` } as CSSProperties) : undefined}
          className={cn(
            "bg-card",
            docked
              ? cn(
                  // Ghim cột phải: trượt như drawer. Bề rộng chạy 0 ↔ cột chat (nội dung chính co / giãn theo), khung chat
                  // giữ nguyên bề rộng và bám mép phải (justify-end), phần thừa bị cắt → mép trái trượt vào / ra.
                  // Không dùng display:none để chuyển động (và ô hỏi bật lên trong khung) chạy được.
                  "sticky top-(--app-header-height) flex h-[calc(100dvh-var(--app-header-height))] shrink-0 justify-end self-start overflow-clip",
                  "[--incident-chat-width:clamp(22rem,33.33vw,30rem)] duration-200 ease-out motion-reduce:transition-none",
                  chatOpen
                    ? "visible w-(--incident-chat-width) transition-[width]"
                    : "invisible w-0 transition-[width,visibility]",
                  chatWidth.resizing && "transition-none select-none",
                )
              : cn(
                  "fixed top-0 right-0 z-40 flex h-dvh w-full border-l shadow-2xl duration-200 sm:w-112",
                  chatExpanded ? "lg:w-[66.66vw]" : "lg:w-[33.33vw]",
                  chatOpen ? "visible translate-x-0 transition-[translate,width]" : "invisible translate-x-full transition-[translate,visibility,width]",
                ),
          )}
        >
          {docked && chatOpen ? (
            <ChatResizeHandle
              panelRef={chatRef}
              width={chatWidth.width}
              setWidth={chatWidth.setWidth}
              setResizing={chatWidth.setResizing}
            />
          ) : null}
          {chatUsed ? (
            <IncidentChat
              incident={data}
              onCite={onCite}
              onClose={closeChat}
              docked={docked}
              onToggleDock={canDock ? toggleDock : undefined}
              expanded={chatExpanded}
              onToggleExpand={docked ? undefined : () => setChatExpanded((v) => !v)}
              question={chatQuestion}
              open={chatOpen}
              className={docked ? "w-(--incident-chat-width) shrink-0 border-l" : "w-full"}
            />
          ) : null}
        </div>
      </div>
    </EvidenceNavProvider>
  );
}
