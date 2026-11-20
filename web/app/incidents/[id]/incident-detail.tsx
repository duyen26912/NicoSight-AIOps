"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id} và poll 3 giây để thấy executing → executed / failed. NEXT_PUBLIC_USE_MOCKS=1 → mock.
//
// Bố cục một màn hình (desktop ≥ lg): chiều cao = 100dvh − top bar (--app-header-height), trang không cuộn.
//   [Tiêu đề + badge + meta | làm mới + nút thao tác đề xuất (Gửi duyệt / Accept / Cancel) ở góc trên phải]
//   [4 KPI chẩn đoán]
//   [Tabs: Phân tích AI · Alert · Evidence · Timeline (cuộn trong)] | [Đề xuất khắc phục (cuộn trong, Tiến trình ghim đáy)]
// Tablet / mobile: xếp dọc tự nhiên, cho phép cuộn trang.
import {
  AlertTriangleIcon,
  ArrowLeftIcon,
  BellIcon,
  FileSearchIcon,
  HistoryIcon,
  RefreshCwIcon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect } from "react";

import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { formatClock, formatDateTime, incidentSummary } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import type { IncidentDetail, Proposal } from "@/lib/types";
import { cn } from "@/lib/utils";

import { AlertsTable, EvidenceGrid, TimelineList } from "./evidence-cards";
import { DETAIL_POLL_MS, useIncidentDetail } from "./hooks";
import { setMockActor } from "./mock-backend";
import { ActionError, ProposalActions, ProposalSection, useProposalAction, type ProposalActionState } from "./proposal-panel";
import { RcaAnalysis, RcaStats } from "./rca-panel";

/** Khung trang: vừa khít viewport trên desktop, cuộn tự nhiên trên màn nhỏ. */
// lg:flex-none: flex-1 (basis 0) sẽ bỏ qua height trong cột flex không cố định chiều cao → trang lại dài theo nội dung.
const PAGE =
  "flex flex-1 flex-col gap-4 p-4 md:p-6 lg:h-[calc(100dvh-var(--app-header-height))] lg:flex-none lg:py-5";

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

function Header({
  incident,
  updatedAt,
  loading,
  onRefresh,
  action,
}: {
  incident: IncidentDetail;
  updatedAt: Date | null;
  loading: boolean;
  onRefresh: () => void;
  action: ProposalActionState;
}) {
  const summary = incidentSummary(incident);
  const sources = [...new Set(incident.alerts.map((a) => a.source))];
  return (
    <div className="flex shrink-0 flex-wrap items-start gap-3">
      <BackLink />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold tracking-tight md:text-2xl">
            Incident <span className="font-mono">{incident.id}</span>
          </h1>
          <SeverityBadge severity={incident.severity} className="h-6 px-2.5" />
          <StatusBadge status={incident.status} className="h-6 px-2.5 text-sm" />
        </div>
        <p className="mt-0.5 truncate text-sm text-muted-foreground">
          {summary ? <span className="font-medium text-foreground">{summary}</span> : null}
          {summary ? " · " : null}
          Bắt đầu {formatDateTime(incident.opened_at)} · {incident.alert_ids.length} alert đã gom
          {sources.length ? ` · nguồn: ${sources.join(", ")}` : ""}
          {incident.resolved_at ? ` · xử lý xong ${formatDateTime(incident.resolved_at)}` : ""}
        </p>
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        <span className="hidden text-xs text-muted-foreground sm:inline">
          {USE_MOCKS ? "Dữ liệu mẫu (mock)" : `Tự cập nhật mỗi ${DETAIL_POLL_MS / 1000} giây`}
          {updatedAt ? ` · lần cuối ${formatClock(updatedAt)}` : null}
        </span>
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

/** Tab nội dung chi tiết: mỗi tab cuộn bên trong khung trên desktop. */
function DetailTabs({ incident, className }: { incident: IncidentDetail; className?: string }) {
  const evidence = incident.rca?.evidence ?? [];
  const panel = "min-h-0 lg:overflow-y-auto";
  return (
    <Card className={cn("gap-0 py-0", className)}>
      <Tabs defaultValue="analysis" className="min-h-0 flex-1 gap-0">
        <div className="shrink-0 overflow-x-auto border-b px-3">
          <TabsList variant="line" className="h-11 gap-2">
            <TabsTrigger value="analysis" className="px-2">
              <SparklesIcon aria-hidden />
              Phân tích AI
            </TabsTrigger>
            <TabsTrigger value="alerts" className="px-2">
              <BellIcon aria-hidden />
              Alert <TabCount n={incident.alerts.length} />
            </TabsTrigger>
            <TabsTrigger value="evidence" className="px-2">
              <FileSearchIcon aria-hidden />
              Evidence <TabCount n={evidence.length} />
            </TabsTrigger>
            <TabsTrigger value="timeline" className="px-2">
              <HistoryIcon aria-hidden />
              Timeline <TabCount n={incident.timeline.length} />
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
        <TabsContent value="timeline" className={panel}>
          <TimelineList events={incident.timeline} />
        </TabsContent>
      </Tabs>
    </Card>
  );
}

export function IncidentDetailView({ id }: { id: string }) {
  const { user } = useAuth();
  const { data, error, loading, updatedAt, refresh, mutate } = useIncidentDetail(id);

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
    return (
      <main className={PAGE}>
        {loading ? (
          <div className="flex min-h-0 flex-1 flex-col gap-4" aria-busy="true" aria-label="Đang tải incident">
            <div className="flex items-center gap-3">
              <BackLink />
              <div className="space-y-2">
                <Skeleton className="h-7 w-80 max-w-full" />
                <Skeleton className="h-4 w-96 max-w-full" />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
              {Array.from({ length: 4 }, (_, i) => (
                <Skeleton key={i} className="h-20" />
              ))}
            </div>
            <div className="grid min-h-64 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(22rem,28rem)]">
              <Skeleton className="h-full min-h-64" />
              <Skeleton className="h-full min-h-64" />
            </div>
          </div>
        ) : (
          <>
            <BackLink />
            <Card role="alert" className="max-w-xl gap-3 px-6">
              <h1 className="text-xl font-semibold">{error?.status === 404 ? "Không tìm thấy incident" : "Không tải được incident"}</h1>
              <p className="text-muted-foreground">
                {error?.status === 404 ? (
                  <>
                    Không có incident <span className="font-mono">{id}</span>.
                  </>
                ) : (
                  (error?.message ?? "Lỗi không xác định")
                )}
              </p>
              {error?.status !== 404 ? (
                <Button variant="outline" className="self-start" onClick={refresh}>
                  <RefreshCwIcon aria-hidden />
                  Thử lại
                </Button>
              ) : null}
            </Card>
          </>
        )}
      </main>
    );
  }

  return (
    <main className={PAGE}>
      <Header incident={data} updatedAt={updatedAt} loading={loading} onRefresh={refresh} action={proposalAction} />

      {proposalAction.error ? (
        <ActionError error={proposalAction.error} onDismiss={proposalAction.clearError} className="shrink-0" />
      ) : null}

      {error ? (
        <div
          role="alert"
          className="flex shrink-0 items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
        >
          <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>Không cập nhật được ({error.message}). Đang hiển thị dữ liệu lần tải trước.</span>
        </div>
      ) : null}

      <RcaStats incident={data} />

      <div className="grid gap-4 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(22rem,26rem)] lg:grid-rows-[minmax(0,1fr)] xl:grid-cols-[minmax(0,1fr)_minmax(24rem,30rem)]">
        <DetailTabs incident={data} className="lg:min-h-0" />
        <ProposalSection incident={data} onProposalChange={onProposalChange} className="lg:min-h-0" />
      </div>
    </main>
  );
}
