"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id}: tải lại ngay khi WebSocket báo thay đổi; poll dự phòng 3 s (đang chạy) / 15 s (yên),
// 30 s khi có WebSocket; dừng khi Pause (lib/live-updates.tsx). NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục (G5-22): trang cuộn dọc; cột chat bên phải dính theo màn hình.
//   [Tiêu đề + badge + meta + Incident Commander (G5-21) | làm mới]                     | Trợ lý AI (≥ xl, thu gọn được;
//   [Dòng tiêu đề dựng theo mẫu: kết luận → ảnh hưởng người dùng]                       |  < xl: nút mở Sheet bên phải)
//   [Tabs: Tổng quan · Top-5 & đã loại · Phân tích AI · Alert · Bằng chứng · Nguồn tham khảo · Dòng thời gian · ...] |
// Tab mặc định "Tổng quan" (overview-panel.tsx): Làm gì bây giờ (card Đề xuất: Gửi duyệt / Duyệt / Từ chối) → Ảnh hưởng
// → Nguyên nhân → Bằng chứng → Vừa thay đổi gì → Diễn biến → Độ phủ → Thông tin incident. Bỏ 4 KPI đầu trang (G5-22).
// Màn < 1500px khi mở chat: thu gọn sidebar điều hướng để cột chính đủ rộng (trả lại như cũ khi rời trang).
import {
  ActivityIcon,
  ArrowLeftIcon,
  BellIcon,
  ClipboardListIcon,
  FileSearchIcon,
  HistoryIcon,
  LayoutDashboardIcon,
  LibraryIcon,
  ListOrderedIcon,
  RefreshCwIcon,
  SearchXIcon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, formatShortDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { ErrorBanner, errorMessage, ErrorState } from "@/components/states/error-state";
import { DetailPageSkeleton } from "@/components/states/page-skeleton";
import { Card } from "@/components/ui/card";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useSidebar } from "@/components/ui/sidebar";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { IncidentContext, IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { ActivityPanel } from "./activity-panel";
import { CitationsPanel } from "./citations-panel";
import { CommanderControl } from "./commander-control";
import { AlertsTable, EvidenceGrid, TimelineList } from "./evidence-cards";
import { contextVersion, useIncidentContext, useIncidentDetail } from "./hooks";
import { IncidentChat } from "./incident-chat";
import { setMockActor } from "./mock-backend";
import { evidenceAnchor, headline, type HeadlineTone } from "./overview";
import { OverviewPanel, type DetailTab } from "./overview-panel";
import { PostMortemPanel } from "./postmortem-panel";
import { RcaAnalysis } from "./rca-panel";
import { SuspectsPanel } from "./suspects-panel";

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
}: {
  incident: IncidentDetail;
  onCommanderChange: () => void;
  updatedAt: Date | null;
  loading: boolean;
  fetching: boolean;
  pollMs: number | null;
  onRefresh: () => void;
}) {
  const summary = incidentSummary(incident);
  return (
    <div className="flex shrink-0 flex-wrap items-start gap-3">
      <BackLink />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold tracking-tight md:text-2xl">
            Incident <span className="font-mono">{incident.id}</span>
          </h1>
          <SeverityBadge severity={incident.severity} />
          <StatusBadge status={incident.status} needsHuman={needsHumanAction(incident)} />
        </div>
        {/* Dạng gọn: "ServiceLatencyHigh, phát hiện lúc 20 Th11, 09:30, gồm 1 alert" (không giây, không nguồn alert). */}
        <p className="mt-1 truncate text-sm text-muted-foreground">
          {summary ? <span className="font-medium text-foreground">{summary}</span> : null}
          {summary ? ", p" : "P"}hát hiện lúc {formatShortDateTime(incident.opened_at)}, gồm {alertCountLabel(incident.alert_ids.length)}
        </p>
        {/* G5-21: Incident Commander — một người chịu trách nhiệm, chỉ IC gửi duyệt đề xuất. */}
        <div className="mt-2">
          <CommanderControl incident={incident} onChanged={onCommanderChange} />
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        <MetaLine className="hidden text-xs text-muted-foreground sm:inline-flex">
          <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
        </MetaLine>
        <Button variant="outline" size="icon-lg" className="bg-card" onClick={onRefresh} aria-label="Làm mới" disabled={loading}>
          <RefreshCwIcon aria-hidden />
        </Button>
      </div>
    </div>
  );
}

const HEADLINE_TONE: Record<HeadlineTone, string> = {
  critical: "border-l-critical",
  warning: "border-l-warning",
  info: "border-l-info",
  success: "border-l-success",
};

/** Một câu đầu trang dựng theo mẫu (không LLM): kết luận → ảnh hưởng người dùng; dòng phụ: đường lan truyền / số alert. */
function Headline({ incident, ctx }: { incident: IncidentDetail; ctx: IncidentContext | null }) {
  const h = headline(incident, ctx);
  return (
    <div className={cn("rounded-lg border border-l-4 bg-card px-4 py-3", HEADLINE_TONE[h.tone])}>
      <p className="text-base font-semibold wrap-break-word md:text-lg">{h.title}</p>
      {h.sub ? <p className="mt-0.5 text-sm text-muted-foreground">{h.sub}</p> : null}
    </div>
  );
}

function TabCount({ n }: { n: number }) {
  return (
    <Badge variant="secondary" className="h-4.5 min-w-4.5 px-1.5 text-[11px] tabular-nums">
      {n}
    </Badge>
  );
}

/** Tab trigger: padding ngang rộng hơn (px-4 thay px-2) cho thoáng; chiều cao, khoảng cách, icon, font, trạng thái giữ nguyên. */
const TAB_TRIGGER = "px-4";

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
    <Card className={cn("@container gap-0 py-0", className)}>
      <Tabs value={tab} onValueChange={(v) => onTab(v as DetailTab)} className="gap-0">
        {/* overflow-y-hidden: overflow-x-auto kéo theo cuộn dọc vì nội dung cao hơn 1px → trình duyệt hiện mũi tên cuộn
            ▲▼ thừa ở cuối hàng tab. Màn hẹp vẫn cuộn ngang được. */}
        <div className="shrink-0 overflow-x-auto overflow-y-hidden border-b px-3">
          <TabsList variant="line" className="h-11 gap-2">
            <TabsTrigger value="overview" className={TAB_TRIGGER}>
              <LayoutDashboardIcon aria-hidden />
              Tổng quan
            </TabsTrigger>
            <TabsTrigger value="suspects" className={TAB_TRIGGER}>
              <ListOrderedIcon aria-hidden />
              Top-5 & đã loại
            </TabsTrigger>
            <TabsTrigger value="analysis" className={TAB_TRIGGER}>
              <SparklesIcon aria-hidden />
              Phân tích AI
            </TabsTrigger>
            <TabsTrigger value="alerts" className={TAB_TRIGGER}>
              <BellIcon aria-hidden />
              Alert <TabCount n={incident.alerts.length} />
            </TabsTrigger>
            <TabsTrigger value="evidence" className={TAB_TRIGGER}>
              <FileSearchIcon aria-hidden />
              Bằng chứng <TabCount n={evidence.length} />
            </TabsTrigger>
            <TabsTrigger value="sources" className={TAB_TRIGGER}>
              <LibraryIcon aria-hidden />
              Nguồn tham khảo <TabCount n={citations.length} />
            </TabsTrigger>
            <TabsTrigger value="timeline" className={TAB_TRIGGER}>
              <HistoryIcon aria-hidden />
              Dòng thời gian <TabCount n={incident.timeline.length} />
            </TabsTrigger>
            <TabsTrigger value="postmortem" className={TAB_TRIGGER}>
              <ClipboardListIcon aria-hidden />
              Post-mortem
            </TabsTrigger>
            <TabsTrigger value="activity" className={TAB_TRIGGER}>
              <ActivityIcon aria-hidden />
              Hoạt động
            </TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="overview" className={panel}>
          <OverviewPanel
            incident={incident}
            ctx={ctx}
            ctxError={ctxError}
            ctxLoading={ctxLoading}
            onProposalChange={onProposalChange}
            onRefresh={onRefresh}
            onTab={onTab}
          />
        </TabsContent>
        <TabsContent value="suspects" className={panel}>
          <SuspectsPanel incident={incident} />
        </TabsContent>
        <TabsContent value="analysis" className={panel}>
          <RcaAnalysis incident={incident} />
        </TabsContent>
        <TabsContent value="alerts" className={panel}>
          <AlertsTable alerts={incident.alerts} />
        </TabsContent>
        <TabsContent value="evidence" className={panel}>
          <EvidenceGrid evidence={evidence} ruledOut={incident.rca?.ruled_out ?? []} />
        </TabsContent>
        <TabsContent value="sources" className={panel}>
          <CitationsPanel incident={incident} />
        </TabsContent>
        <TabsContent value="timeline" className={panel}>
          <TimelineList incident={incident} />
        </TabsContent>
        <TabsContent value="postmortem" className={panel}>
          <PostMortemPanel incident={incident} />
        </TabsContent>
        <TabsContent value="activity" className={panel}>
          <ActivityPanel incidentId={incident.id} />
        </TabsContent>
      </Tabs>
    </Card>
  );
}

const CHAT_OPEN_KEY = "itops.incident-chat.open";
const NARROW_FOR_CHAT = "(max-width: 1499px)";
const HIGHLIGHT = ["ring-2", "ring-primary", "ring-offset-2"];

const WIDE_FOR_CHAT = "(min-width: 1280px)"; // = xl: cột chat cạnh trang; hẹp hơn thì Sheet

/** Màn đủ rộng cho cột chat. Chỉ mount MỘT bản chat (cột hoặc Sheet): hai bản cùng khoá localStorage sẽ ghi đè nhau. */
function subscribeWide(onChange: () => void) {
  const mq = window.matchMedia(WIDE_FOR_CHAT);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

function useWideForChat(): boolean {
  return useSyncExternalStore(subscribeWide, () => window.matchMedia(WIDE_FOR_CHAT).matches, () => true);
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

/** Mở chat trên màn < 1500px: thu gọn sidebar điều hướng; rời trang / đóng chat thì trả lại như cũ. */
function useCollapseSidebarFor(chatOpen: boolean) {
  const { open, setOpen, isMobile } = useSidebar();
  useEffect(() => {
    if (!chatOpen || isMobile || !open || !window.matchMedia(NARROW_FOR_CHAT).matches) return;
    setOpen(false);
    return () => setOpen(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy khi mở / đóng chat, không theo từng lần đổi `open`
  }, [chatOpen, isMobile]);
}

export function IncidentDetailView({ id }: { id: string }) {
  const { user } = useAuth();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh, mutate } = useIncidentDetail(id);
  const context = useIncidentContext(id, contextVersion(data));
  const [tab, setTab] = useState<DetailTab>("overview");
  const [chatOpen, setChatOpen] = useState(true);
  const [chatSheet, setChatSheet] = useState(false); // màn < xl
  const wide = useWideForChat();
  useCollapseSidebarFor(chatOpen && wide);

  // Nhớ chat đang thu gọn hay mở giữa các trang incident (callback hẹn giờ: không setState trực tiếp trong effect).
  useEffect(() => {
    const t = setTimeout(() => setChatOpen(window.localStorage.getItem(CHAT_OPEN_KEY) !== "0"), 0);
    return () => clearTimeout(t);
  }, []);
  const toggleChat = (open: boolean) => {
    setChatOpen(open);
    try {
      window.localStorage.setItem(CHAT_OPEN_KEY, open ? "1" : "0");
    } catch {
      // không lưu được: chỉ mất ghi nhớ
    }
  };

  // Bấm ID bằng chứng trong câu trả lời chat: cuộn tới (Tổng quan có 3 cái mạnh nhất), không có thì sang tab Bằng chứng.
  const onCite = useCallback((evidenceId: string) => {
    setChatSheet(false);
    if (focusEvidence(evidenceId)) return;
    setTab("evidence");
    setTimeout(() => focusEvidence(evidenceId), 120);
  }, []);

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

  const chat = (className?: string, onClose?: () => void) => (
    <IncidentChat incident={data} onCite={onCite} onClose={onClose} className={className} />
  );

  return (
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

        <Headline incident={data} ctx={context.data} />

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
      </main>

      {/* ≥ xl: cột chat dính bên phải, thu gọn được. < xl: nút nổi mở Sheet bên phải. */}
      {wide && chatOpen ? (
        <aside className="sticky top-(--app-header-height) flex h-[calc(100svh-var(--app-header-height))] w-96 shrink-0 border-l">
          {chat("w-full", () => toggleChat(false))}
        </aside>
      ) : (
        <Button
          size="lg"
          className="fixed right-6 bottom-6 z-30 rounded-full shadow-lg"
          onClick={() => (wide ? toggleChat(true) : setChatSheet(true))}
        >
          <SparklesIcon aria-hidden />
          Hỏi trợ lý AI
        </Button>
      )}
      <Sheet open={!wide && chatSheet} onOpenChange={setChatSheet}>
        <SheetContent side="right" className="w-full gap-0 p-0 sm:max-w-md">
          <SheetHeader className="sr-only">
            <SheetTitle>Trợ lý AI</SheetTitle>
            <SheetDescription>Hỏi trợ lý AI về incident này</SheetDescription>
          </SheetHeader>
          {chat("h-full")}
        </SheetContent>
      </Sheet>
    </div>
  );
}
