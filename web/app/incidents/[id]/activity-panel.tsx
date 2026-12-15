"use client";

// Mục "Hoạt động" trong tab Dòng thời gian (G5-05, G5-04): ai xem incident, gửi duyệt, duyệt hoặc từ chối kèm lý do, lúc hệ thống thực thi và kết
// quả, cả lần bị chặn. Đọc GET /audit?incident_id=; nhãn và badge dùng lại của trang Nhật ký audit để hai nơi nói cùng một thứ.
// API còn 501 (backend cũ chưa có G5-04) thì báo "chưa sẵn sàng" thay vì lỗi.
import { ActivityIcon, RefreshCwIcon, TriangleAlertIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ActionBadge, OutcomeBadge } from "@/app/audit/badges";
import { formatFull } from "@/app/audit/display";
import { EmptyState } from "@/components/states/empty-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApiError } from "@/lib/api";
import type { AuditLog } from "@/lib/types";

import { getIncidentAudit, toApiError } from "./detail-api";
import { activityRows, type ActivityRow } from "./postmortem";

function Row({ row }: { row: ActivityRow }) {
  return (
    <li className="flex flex-col gap-1.5 px-4 py-3 sm:flex-row sm:items-start sm:gap-4">
      <time dateTime={row.at} className="shrink-0 text-xs text-muted-foreground tabular-nums sm:w-40 sm:pt-1">
        {formatFull(row.at)}
      </time>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-foreground">{row.actor}</span>
          {row.role ? <span className="text-xs text-muted-foreground">{row.role}</span> : null}
          <ActionBadge action={row.action} />
          <OutcomeBadge outcome={row.outcome} />
        </div>
        {row.target ? <p className="font-mono text-xs text-muted-foreground">{row.target}</p> : null}
        {row.note ? <p className="text-xs leading-relaxed text-muted-foreground wrap-break-word">{row.note}</p> : null}
      </div>
    </li>
  );
}

export function ActivityPanel({ incidentId }: { incidentId: string }) {
  const [log, setLog] = useState<AuditLog | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setLog(await getIncidentAudit(incidentId));
      setError(null);
    } catch (e) {
      setError(toApiError(e));
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  const reload = () => {
    setLoading(true);
    void load();
  };

  useEffect(() => {
    const t = setTimeout(() => void load(), 0); // trong callback hẹn giờ: tránh setState đồng bộ trong effect
    return () => clearTimeout(t);
  }, [load]);

  if (!log) {
    if (loading) {
      return (
        <div className="space-y-3 p-4" aria-busy>
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      );
    }
    const notReady = error?.status === 501;
    return (
      <EmptyState
        icon={TriangleAlertIcon}
        className="px-4"
        action={
          <Button variant="outline" size="sm" onClick={() => reload()}>
            <RefreshCwIcon aria-hidden />
            Thử lại
          </Button>
        }
      >
        {notReady ? "Hoạt động chưa sẵn sàng: backend chưa hỗ trợ lọc nhật ký theo incident." : `Không tải được hoạt động: ${error?.message ?? "lỗi không xác định"}`}
      </EmptyState>
    );
  }

  const rows = activityRows(log);
  if (!rows.length) {
    return (
      <EmptyState icon={ActivityIcon} className="px-4">
        Chưa có hoạt động nào được ghi cho incident này.
      </EmptyState>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-2 border-b px-4 py-2 text-xs text-muted-foreground">
        <span>{rows.length} hoạt động, mới nhất trước</span>
        <Button variant="ghost" size="sm" onClick={() => reload()} disabled={loading}>
          <RefreshCwIcon className={loading ? "animate-spin" : undefined} aria-hidden />
          Tải lại
        </Button>
      </div>
      <ul className="divide-y">
        {rows.map((r) => (
          <Row key={r.id} row={r} />
        ))}
      </ul>
    </div>
  );
}
