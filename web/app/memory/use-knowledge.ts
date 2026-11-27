"use client";

// Hook trang Memory (G4-15): tải tổng quan + lý do reject + danh sách runbook một lượt. Kho ít đổi (chỉ khi
// Team Lead từ chối / thu hồi hoặc ingest lại) → không poll, có nút Làm mới; thu hồi xong cập nhật tại chỗ.
import { useCallback, useEffect, useRef, useState } from "react";

import type { ApiError } from "@/lib/api";
import { getAllRejections, getKnowledgeSummary, getRunbooks } from "@/lib/knowledge-api";
import { usePolling } from "@/lib/live-updates";
import type { KnowledgeSummary, RejectionMemoryItem, RunbookSummary } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";
import { useLoginRedirect } from "../incidents/[id]/hooks";

export interface KnowledgeData {
  summary: KnowledgeSummary;
  rejections: RejectionMemoryItem[];
  runbooks: RunbookSummary[];
}

export interface KnowledgeState {
  data: KnowledgeData | null;
  /** Lỗi lần tải gần nhất; dữ liệu cũ vẫn giữ. */
  error: ApiError | null;
  loading: boolean;
  fetching: boolean;
  updatedAt: Date | null;
  refresh: () => void;
  /** Thay một lý do reject sau khi thu hồi thành công (không chờ tải lại cả trang). */
  replaceRejection: (item: RejectionMemoryItem) => void;
}

export function useKnowledge(): KnowledgeState {
  const toLogin = useLoginRedirect();
  const [data, setData] = useState<KnowledgeData | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const inFlight = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setFetching(true);
    try {
      const [summary, rejections, runbooks] = await Promise.all([getKnowledgeSummary(), getAllRejections(), getRunbooks()]);
      if (!mounted.current) return;
      setData({ summary, rejections, runbooks });
      setError(null);
      setUpdatedAt(new Date());
    } catch (e) {
      if (!mounted.current) return;
      const err = toApiError(e);
      if (err.status === 401) toLogin();
      setError(err);
    } finally {
      inFlight.current = false;
      if (mounted.current) {
        setLoading(false);
        setFetching(false);
      }
    }
  }, [toLogin]);

  // Tải một lần khi mở trang (pollMs = null: không poll), dùng chung cơ chế với các trang khác.
  usePolling(useCallback(() => void load(), [load]), null);

  const replaceRejection = useCallback((item: RejectionMemoryItem) => {
    setData((d) => {
      if (!d) return d;
      const was = d.rejections.find((r) => r.id === item.id);
      const moved = was && was.status === "active" && item.status === "retracted";
      return {
        ...d,
        rejections: d.rejections.map((r) => (r.id === item.id ? item : r)),
        summary: moved
          ? {
              ...d.summary,
              rejections_active: Math.max(0, d.summary.rejections_active - 1),
              rejections_retracted: d.summary.rejections_retracted + 1,
            }
          : d.summary,
      };
    });
  }, []);

  return { data, error, loading, fetching, updatedAt, refresh: useCallback(() => void load(), [load]), replaceRejection };
}
