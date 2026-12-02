"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id}: tải lại ngay khi WebSocket báo thay đổi; poll dự phòng 3 s (đang chạy) / 15 s (yên),
// 30 s khi có WebSocket; dừng khi Pause (lib/live-updates.tsx). NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục: chỉ TRANG cuộn dọc — không khu vực nào cao cố định / cuộn bên trong (tránh "kẹt cuộn" và nội dung bị che).
//   [Tiêu đề + badge + meta + Incident Commander (G5-21) | làm mới]
//   [4 KPI chẩn đoán]
//   Desktop (≥ xl):  [Tabs: Phân tích AI · Alert · Bằng chứng · Nguồn tham khảo · Dòng thời gian · Post-mortem · Hoạt động | Đề xuất khắc phục]
//                    [  (cao theo nội dung)                                                     | Thông tin incident]
//   Màn hẹp (< xl):  Đề xuất khắc phục → Tabs → Thông tin incident (một cột).
// Nút Gửi duyệt / Duyệt / Từ chối nằm NGAY trong card Đề xuất, dưới lệnh đề xuất — quyết định và nội dung ở cùng một chỗ.
import {
  ActivityIcon,
  ArrowLeftIcon,
  BellIcon,
  ClipboardListIcon,
  FileSearchIcon,
  HistoryIcon,
  LibraryIcon,
  RefreshCwIcon,
  SearchXIcon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, formatShortDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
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

import { ActivityPanel } from "./activity-panel";
import { CitationsPanel } from "./citations-panel";
import { CommanderControl } from "./commander-control";
import { AlertsTable, EvidenceGrid, TimelineList } from "./evidence-cards";
import { useIncidentDetail } from "./hooks";
import { IncidentInfoCard } from "./incident-info";
import { setMockActor } from "./mock-backend";
import { PostMortemPanel } from "./postmortem-panel";
import { ProposalSection } from "./proposal-panel";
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
function DetailTabs({ incident, className }: { incident: IncidentDetail; className?: string }) {
  const evidence = incident.rca?.evidence ?? [];
  const citations = incident.rca?.citations ?? [];
  const panel = "min-w-0";
  return (
    <Card className={cn("@container gap-0 py-0", className)}>
      <Tabs defaultValue="analysis" className="gap-0">
        {/* overflow-y-hidden: overflow-x-auto kéo theo cuộn dọc vì nội dung cao hơn 1px → trình duyệt hiện mũi tên cuộn
            ▲▼ thừa ở cuối hàng tab. Màn hẹp vẫn cuộn ngang được. */}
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

      <RcaStats incident={data} />

      {/* Thứ tự DOM = thứ tự màn hẹp (một cột): Đề xuất → Tabs → Thông tin incident. Desktop (≥ xl): Tabs cột trái trải
          2 hàng; cột phải (26rem) Đề xuất ở trên, Thông tin incident ngay dưới. Hàng 2 = 1fr → phần cao dư của Tabs dồn
          vào hàng 2 (dưới Thông tin incident), Đề xuất và Thông tin incident luôn sát nhau. gap-6 = spacing toàn trang. */}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_26rem] xl:grid-rows-[auto_1fr]">
        <ProposalSection
          incident={data}
          onProposalChange={onProposalChange}
          onRefresh={refresh}
          className="xl:col-start-2 xl:row-start-1"
        />
        <DetailTabs incident={data} className="xl:col-start-1 xl:row-span-2 xl:row-start-1" />
        <IncidentInfoCard incident={data} className="xl:col-start-2 xl:row-start-2" />
      </div>
    </main>
  );
}
