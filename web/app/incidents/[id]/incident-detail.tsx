"use client";

// Màn 2.4 Chi tiết incident (MVP-12): alert đã gom, kết luận agent + top-5, evidence, đề xuất + Accept / Cancel.
// Đọc GET /api/v1/incidents/{id} và poll 3 giây để thấy executing → executed / failed. NEXT_PUBLIC_USE_MOCKS=1 → mock.
import { AlertTriangleIcon, ArrowLeftIcon, RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth, USE_MOCKS } from "@/lib/auth";
import type { IncidentDetail, Proposal } from "@/lib/types";

import { SeverityBadge, StatusBadge } from "./badges";
import { formatClock, formatDateTime, incidentSummary } from "./display";
import { AlertsCard, EvidenceCard, PropagationCard } from "./evidence-cards";
import { DETAIL_POLL_MS, useIncidentDetail } from "./hooks";
import { setMockActor } from "./mock-backend";
import { ProposalSection } from "./proposal-panel";
import { RcaPanel } from "./rca-panel";

function BackLink() {
  return (
    <Link href="/incidents" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeftIcon className="size-4" aria-hidden />
      Danh sách incident
    </Link>
  );
}

function upsertProposal(list: Proposal[], p: Proposal): Proposal[] {
  return list.some((x) => x.id === p.id) ? list.map((x) => (x.id === p.id ? p : x)) : [p, ...list];
}

function Header({ incident }: { incident: IncidentDetail }) {
  const summary = incidentSummary(incident);
  const sources = [...new Set(incident.alerts.map((a) => a.source))];
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">
          Incident <span className="font-mono">{incident.id}</span>
        </h1>
        {summary ? <p className="mt-1 text-base">{summary}</p> : null}
        <p className="mt-1 text-sm text-muted-foreground">
          Bắt đầu {formatDateTime(incident.opened_at)} · {incident.alert_ids.length} alert đã gom
          {sources.length ? ` · nguồn: ${sources.join(", ")}` : ""}
          {incident.resolved_at ? ` · xử lý xong ${formatDateTime(incident.resolved_at)}` : ""}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <SeverityBadge severity={incident.severity} className="py-1" />
        <StatusBadge status={incident.status} className="py-1 text-sm" />
      </div>
    </div>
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

  if (!data) {
    return (
      <main className="flex-1 space-y-6 p-4 md:p-8">
        <BackLink />
        {loading ? (
          <div className="space-y-4" aria-busy="true" aria-label="Đang tải incident">
            <Skeleton className="h-9 w-80" />
            <Skeleton className="h-4 w-96 max-w-full" />
            <div className="grid gap-4 lg:grid-cols-5">
              <Skeleton className="h-64 lg:col-span-3" />
              <Skeleton className="h-64 lg:col-span-2" />
            </div>
          </div>
        ) : (
          <div role="alert" className="space-y-3 rounded-lg border p-6">
            <h1 className="text-xl font-semibold">
              {error?.status === 404 ? "Không tìm thấy incident" : "Không tải được incident"}
            </h1>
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
              <Button variant="outline" onClick={refresh}>
                <RefreshCwIcon aria-hidden />
                Thử lại
              </Button>
            ) : null}
          </div>
        )}
      </main>
    );
  }

  return (
    <main className="flex-1 space-y-6 p-4 md:p-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <BackLink />
        <span className="text-xs text-muted-foreground">
          {USE_MOCKS ? "Dữ liệu mẫu (mock)" : `Tự cập nhật mỗi ${DETAIL_POLL_MS / 1000} giây`}
          {updatedAt ? ` · lần cuối ${formatClock(updatedAt)}` : null}
        </span>
      </div>

      <Header incident={data} />

      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
        >
          <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>Không cập nhật được ({error.message}). Đang hiển thị dữ liệu lần tải trước.</span>
        </div>
      ) : null}

      <div className="grid items-start gap-4 lg:grid-cols-5">
        <div className="min-w-0 space-y-4 lg:col-span-3">
          <PropagationCard incident={data} />
          <AlertsCard alerts={data.alerts} />
        </div>
        <div className="min-w-0 lg:col-span-2">
          <RcaPanel rca={data.rca} status={data.status} />
        </div>
      </div>

      {data.rca ? <EvidenceCard evidence={data.rca.evidence} /> : null}

      <ProposalSection incident={data} onProposalChange={onProposalChange} />
    </main>
  );
}
