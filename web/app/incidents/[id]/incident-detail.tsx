"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id}: tải lại ngay khi WebSocket báo thay đổi; poll dự phòng 3 s (đang chạy) / 15 s (yên),
// 30 s khi có WebSocket; dừng khi Pause (lib/live-updates.tsx). NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục (G5-22): trang cuộn dọc, một cột.
//   [Tiêu đề + badge + meta + Incident Commander (G5-21) | làm mới]
//   [G5-33: NicoSight — card tiến trình 5 bước | card theo bước (kết luận + đề xuất + Duyệt / đang chạy / đã xử lý)]
//   [Chi tiết kỹ thuật — Tabs: Tổng quan · Top-5 & đã loại · Phân tích AI · Alert · Bằng chứng · Nguồn tham khảo · ...]
// Trợ lý AI: nút nổi góc dưới phải, bấm thì mở khung nổi position: fixed từ cạnh phải (đè lên trang, không đổi bố cục).
// Tab mặc định "Tổng quan" (overview-panel.tsx): Ảnh hưởng → Nguyên nhân → Bằng chứng → Vừa thay đổi gì → Diễn biến →
// Độ phủ → card Đề xuất đầy đủ + Thông tin incident. "Làm gì bây giờ" và câu tiêu đề đã gộp vào card tiến trình (G5-33).
import {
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
import { useCallback, useEffect, useRef, useState } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, formatShortDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { ErrorBanner, errorMessage, ErrorState } from "@/components/states/error-state";
import { DetailPageSkeleton } from "@/components/states/page-skeleton";
import { Card } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ApiError } from "@/lib/api";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { IncidentContext, IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { ActivityPanel } from "./activity-panel";
import { CitationsPanel } from "./citations-panel";
import { CommanderControl } from "./commander-control";
import { AlertsTable, EvidenceGrid, SectionTitle, TimelineList } from "./evidence-cards";
import { contextVersion, useIncidentContext, useIncidentDetail } from "./hooks";
import { IncidentChat } from "./incident-chat";
import { setMockActor } from "./mock-backend";
import { evidenceAnchor } from "./overview";
import { OverviewPanel, type DetailTab } from "./overview-panel";
import { PostMortemPanel } from "./postmortem-panel";
import { ProgressOverview } from "./progress-panel";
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
        <p className="mt-(--title-gap) truncate text-sm text-muted-foreground">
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

function TabCount({ n }: { n: number }) {
  return (
    <Badge
      variant="secondary"
      className="h-4.5 min-w-4.5 bg-background px-1.5 text-[11px] tabular-nums in-data-active:bg-active-foreground/20 in-data-active:text-active-foreground"
    >
      {n}
    </Badge>
  );
}

/**
 * Tab dạng viên giống Kho tri thức, rộng bằng card bên dưới; chỗ thừa chia đều vào các tab. Theo bề rộng khung
 * (container): đủ rộng (≥ 73rem) 8 tab một hàng · vừa (≥ 42rem) lưới 4 cột × 2 hàng · hẹp hơn tự xuống hàng, mỗi
 * hàng vẫn lấp đầy. Không cuộn ngang.
 */
const TAB_LIST =
  "flex w-full flex-wrap justify-normal gap-1 group-data-horizontal/tabs:h-auto @2xl:grid @2xl:grid-cols-[repeat(4,auto)] @[73rem]:flex @[73rem]:flex-nowrap";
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
        <TabsList className={TAB_LIST}>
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
        </TabsList>
      </div>
      <Card className="@container gap-0 py-0">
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
        {/* Dòng thời gian gồm cả Hoạt động (trước là tab riêng): diễn biến sự cố ở trên, ai đã làm gì ở dưới. */}
        <TabsContent value="timeline" className={panel}>
          <TimelineList incident={incident} />
          <section className="border-t p-4">
            <SectionTitle hint="Ai đã xem, gửi duyệt, duyệt hoặc từ chối">Hoạt động</SectionTitle>
            <div className="overflow-hidden rounded-lg border">
              <ActivityPanel incidentId={incident.id} />
            </div>
          </section>
        </TabsContent>
        <TabsContent value="postmortem" className={panel}>
          <PostMortemPanel incident={incident} />
        </TabsContent>
      </Card>
    </Tabs>
  );
}

const HIGHLIGHT = ["ring-2", "ring-primary", "ring-offset-2"];

/** Dưới bề rộng này khung chat phủ gần hết màn hình, bấm ID bằng chứng thì đóng chat để thấy bằng chứng. */
const CHAT_SIDE_BY_SIDE = "(min-width: 1024px)";

/** Cuộn tới bằng chứng `id` và tô sáng 2 s. Trả false nếu phần tử chưa có trên trang (tab khác đang mở). */
function focusEvidence(id: string): boolean {
  const el = document.getElementById(evidenceAnchor(id));
  if (!el) return false;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add(...HIGHLIGHT);
  setTimeout(() => el.classList.remove(...HIGHLIGHT), 2000);
  return true;
}

export function IncidentDetailView({ id }: { id: string }) {
  const { user } = useAuth();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh, mutate } = useIncidentDetail(id);
  const context = useIncidentContext(id, contextVersion(data));
  const [tab, setTab] = useState<DetailTab>("overview");
  // Trợ lý AI mặc định đóng. `chatUsed`: chỉ dựng khung chat từ lần mở đầu, sau đó giữ lại (ẩn) để đóng / mở không mất
  // câu đang gõ hay câu trả lời đang chạy.
  const [chatOpen, setChatOpen] = useState(false);
  const [chatUsed, setChatUsed] = useState(false);
  const [chatExpanded, setChatExpanded] = useState(false);
  const [chatQuestion, setChatQuestion] = useState<{ id: number; text: string } | null>(null);
  const chatRef = useRef<HTMLDivElement>(null);
  const chatButtonRef = useRef<HTMLButtonElement>(null);
  // Mở chat thì đưa con trỏ vào ô nhập (effect chạy sau khi khung đã dựng và đã hiện, không cần hẹn giờ).
  useEffect(() => {
    if (chatOpen) chatRef.current?.querySelector("textarea")?.focus();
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
    chatButtonRef.current?.focus();
  };

  // Bấm ID bằng chứng trong câu trả lời chat: cuộn tới (Tổng quan có 3 cái mạnh nhất), không có thì sang tab Bằng chứng.
  const onCite = useCallback((evidenceId: string) => {
    setChatExpanded(false);
    if (!window.matchMedia(CHAT_SIDE_BY_SIDE).matches) setChatOpen(false);
    if (focusEvidence(evidenceId)) return;
    setTab("evidence");
    setTimeout(() => focusEvidence(evidenceId), 120);
  }, []);

  // Nút ở card tiến trình (Xem bằng chứng, post-mortem): mở tab rồi cuộn tới phần chi tiết kỹ thuật.
  const openTab = useCallback((t: DetailTab) => {
    setTab(t);
    requestAnimationFrame(() => document.getElementById("chi-tiet")?.scrollIntoView({ behavior: "smooth", block: "start" }));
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

        <ProgressOverview incident={data} ctx={context.data} onProposalChange={onProposalChange} onTab={openTab} onAsk={askChat} />

        {/* Ngăn phần "NicoSight đang xử lý" với chi tiết kỹ thuật bên dưới. */}
        <Separator />

        <section id="chi-tiet" aria-labelledby="chi-tiet-heading" className="scroll-mt-(--app-header-height) space-y-3">
          <h2 id="chi-tiet-heading" className="text-sm font-semibold tracking-wide text-muted-foreground uppercase">
            Chi tiết kỹ thuật
          </h2>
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
        </section>
      </main>

      <Button
        ref={chatButtonRef}
        size="lg"
        className="fixed right-6 bottom-6 z-30 rounded-full shadow-lg"
        aria-expanded={chatOpen}
        onClick={openChat}
      >
        <SparklesIcon aria-hidden />
        Hỏi trợ lý AI
      </Button>
      {/* Khung nổi (không backdrop): fixed nên trang phía sau giữ nguyên và vẫn cuộn / bấm được. Rộng 1/3 màn hình từ lg;
          màn hẹp hơn 1/3 không đủ để đọc nên rộng hơn. Dưới Dialog / Sheet (z-50) để ngăn bằng chứng vẫn mở đè lên. */}
      <div
        ref={chatRef}
        // contains: bỏ qua Escape từ hộp thoại render qua portal (xác nhận xoá lịch sử).
        onKeyDown={(e) => e.key === "Escape" && e.currentTarget.contains(e.target as Node) && closeChat()}
        className={cn(
          "fixed top-0 right-0 z-40 flex h-dvh w-full border-l bg-card shadow-2xl duration-200 sm:w-112",
          chatExpanded ? "lg:w-[66.66vw]" : "lg:w-[33.33vw]",
          // visibility chỉ chuyển dần lúc đóng; lúc mở phải hiện ngay thì mới đưa được con trỏ vào ô nhập.
          chatOpen ? "visible translate-x-0 transition-[translate,width]" : "invisible translate-x-full transition-[translate,visibility,width]",
        )}
      >
        {chatUsed ? (
          <IncidentChat
            incident={data}
            onCite={onCite}
            onClose={closeChat}
            expanded={chatExpanded}
            onToggleExpand={() => setChatExpanded((v) => !v)}
            question={chatQuestion}
            className="w-full"
          />
        ) : null}
      </div>
    </div>
  );
}
