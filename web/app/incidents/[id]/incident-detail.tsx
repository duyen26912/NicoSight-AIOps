"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id}: tải lại ngay khi WebSocket báo thay đổi; poll dự phòng 3 s (đang chạy) / 15 s (yên),
// 30 s khi có WebSocket; dừng khi Pause (lib/live-updates.tsx). NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục (mọi kích thước màn hình): trang cuộn dọc bình thường, các khu vực xếp dọc, rộng toàn trang.
//   [Tiêu đề + badge + meta | làm mới + nút thao tác đề xuất (Gửi duyệt / Accept / Cancel) ở góc trên phải]
//   [4 KPI chẩn đoán]
//   [Tabs: Phân tích AI, Alert, Evidence, Nguồn tham khảo, Timeline] — cao cố định (480px, desktop 560px); nội dung dài thì cuộn
//                                                         bên trong, tab header luôn ở trên, nội dung không đổi kích thước card.
//   [Đề xuất khắc phục 65% | Thông tin incident 35%] — cao theo nội dung; màn hẹp xếp một cột.
import { ArrowLeftIcon, BellIcon, FileSearchIcon, HistoryIcon, LibraryIcon, RefreshCwIcon, SearchXIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, formatShortDateTime, incidentSummary } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { ErrorBanner, errorMessage, ErrorState } from "@/components/states/error-state";
import { DetailPageSkeleton } from "@/components/states/page-skeleton";
import { Card } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import type { IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { CitationsPanel } from "./citations-panel";
import { AlertsTable, EvidenceGrid, TimelineList } from "./evidence-cards";
import { useIncidentDetail } from "./hooks";
import { IncidentInfoCard } from "./incident-info";
import { setMockActor } from "./mock-backend";
import { ActionError, ProposalActions, ProposalSection, useProposalAction, type ProposalActionState } from "./proposal-panel";
import { RcaAnalysis, RcaStats } from "./rca-panel";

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
  action,
}: {
  incident: IncidentDetail;
  updatedAt: Date | null;
  loading: boolean;
  fetching: boolean;
  pollMs: number | null;
  onRefresh: () => void;
  action: ProposalActionState;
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
          <StatusBadge status={incident.status} />
        </div>
        {/* Dạng gọn: "ServiceLatencyHigh, phát hiện lúc 20 Th11, 09:30, gồm 1 alert" (không giây, không nguồn alert). */}
        <p className="mt-1 truncate text-sm text-muted-foreground">
          {summary ? <span className="font-medium text-foreground">{summary}</span> : null}
          {summary ? ", p" : "P"}hát hiện lúc {formatShortDateTime(incident.opened_at)}, gồm {alertCountLabel(incident.alert_ids.length)}
        </p>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        <MetaLine className="hidden text-xs text-muted-foreground sm:inline-flex">
          <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && !loading} />
        </MetaLine>
        <Button variant="outline" size="icon-lg" className="bg-card" onClick={onRefresh} aria-label="Làm mới" disabled={loading}>
          <RefreshCwIcon aria-hidden />
        </Button>
        {/* đích của nút "Duyệt" ở trang Tổng quan (#quyet-dinh); rỗng khi đề xuất không còn việc để làm */}
        <div id="quyet-dinh" className="flex items-center gap-2 empty:hidden">
          <ProposalActions incident={incident} action={action} />
        </div>
      </div>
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

/**
 * Khu vực Tabs: rộng toàn trang, CAO CỐ ĐỊNH (480px; desktop 560px) — nội dung không làm đổi kích thước card.
 * Header tab cố định phía trên (shrink-0); nội dung tab dài hơn thì cuộn dọc bên trong panel.
 */
const TABS_HEIGHT = "h-120 lg:h-140"; // 480px · 560px

/** Tab trigger: padding ngang rộng hơn (px-4 thay px-2) cho thoáng; chiều cao, khoảng cách, icon, font, trạng thái giữ nguyên. */
const TAB_TRIGGER = "px-4";

function DetailTabs({ incident, className }: { incident: IncidentDetail; className?: string }) {
  const evidence = incident.rca?.evidence ?? [];
  const citations = incident.rca?.citations ?? [];
  const panel = "min-h-0 flex-1 overflow-y-auto";
  return (
    <Card className={cn("gap-0 py-0", TABS_HEIGHT, className)}>
      <Tabs defaultValue="analysis" className="min-h-0 flex-1 gap-0">
        {/* Header tab cố định phía trên. overflow-y-hidden: overflow-x-auto kéo theo cuộn dọc vì nội dung cao hơn 1px
            → trình duyệt hiện mũi tên cuộn ▲▼ thừa ở cuối hàng tab. Màn hẹp vẫn cuộn ngang được. */}
        <div className="shrink-0 overflow-x-auto overflow-y-hidden border-b px-3">
          <TabsList variant="line" className="h-11 gap-2">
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
          </TabsList>
        </div>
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
      </Tabs>
    </Card>
  );
}

export function IncidentDetailView({ id }: { id: string }) {
  const { user } = useAuth();
  const { data, error, loading, fetching, updatedAt, pollMs, refresh, mutate } = useIncidentDetail(id);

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
  // Trạng thái bận / lỗi của nút thao tác ở header (Gửi duyệt / Accept / Cancel).
  const proposalAction = useProposalAction(onProposalChange);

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
    <main className={PAGE}>
      <Header
        incident={data}
        updatedAt={updatedAt}
        loading={loading}
        fetching={fetching}
        pollMs={pollMs}
        onRefresh={refresh}
        action={proposalAction}
      />

      {/* Lỗi Accept / Cancel đã hiện trong hộp thoại của nó; banner trang chỉ cho Gửi duyệt (nút ở header, không có hộp thoại). */}
      {proposalAction.error && proposalAction.failed === "submit" ? (
        <ActionError error={proposalAction.error} onDismiss={proposalAction.clearError} className="shrink-0" />
      ) : null}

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

      <RcaStats incident={data} />

      {/* Tabs rộng toàn trang, cao cố định. Bên dưới: Đề xuất khắc phục 65% | Thông tin incident 35%, căn thẳng phía
          trên; gap-6 = spacing toàn trang. Màn hẹp (< lg) → một cột: Đề xuất trước, Thông tin incident sau. */}
      <DetailTabs incident={data} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,65fr)_minmax(0,35fr)]">
        <ProposalSection incident={data} onProposalChange={onProposalChange} onRefresh={refresh} />
        <IncidentInfoCard incident={data} />
      </div>
    </main>
  );
}
