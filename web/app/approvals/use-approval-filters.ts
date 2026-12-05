"use client";

// Tab và bộ lọc giữ trên URL (?tab=&q=&severity=&impact=&service=&status=&sender=), như danh
// sách incident: gửi link vẫn đúng bộ lọc, quay lại từ trang chi tiết không mất.
import { usePathname, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { SEVERITY_ORDER } from "@/app/incidents/filters";

import { IMPACTS, LISTED_STATUSES, tabOf, TABS, type ApprovalFilters, type ApprovalTab } from "./data";

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

export function useApprovalFilters() {
  const pathname = usePathname();
  const params = useSearchParams();

  const filters = useMemo<ApprovalFilters>(
    () => ({
      q: params.get("q") ?? "",
      severity: pick(params.get("severity"), SEVERITY_ORDER),
      impact: pick(params.get("impact"), IMPACTS),
      service: params.get("service") || null,
      status: pick(params.get("status"), LISTED_STATUSES),
      sender: params.get("sender") || null,
    }),
    [params],
  );
  // Lọc theo trạng thái thì tab phải là tab chứa trạng thái đó.
  const tab: ApprovalTab = (filters.status && tabOf(filters.status)) || pick(params.get("tab"), TABS) || "pending";

  const write = useCallback(
    (changes: Record<string, string | null>) => {
      const next = new URLSearchParams(window.location.search);
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      const qs = next.toString();
      window.history.replaceState(null, "", qs ? `${pathname}?${qs}` : pathname);
    },
    [pathname],
  );

  const setFilter = useCallback(
    <K extends keyof ApprovalFilters>(key: K, value: ApprovalFilters[K]) => {
      // Chọn trạng thái → chuyển sang đúng tab; bỏ chọn thì ở lại tab đang xem.
      if (key === "status") {
        const target = value ? tabOf(value as NonNullable<ApprovalFilters["status"]>) : tab;
        write({ status: value, tab: target });
      } else {
        write({ [key]: value });
      }
    },
    [tab, write],
  );
  const setTab = useCallback((next: ApprovalTab) => write({ tab: next, status: null }), [write]);
  // Xoá bộ lọc giữ nguyên tab đang xem.
  const clearFilters = useCallback(
    () => write({ q: null, severity: null, impact: null, service: null, status: null, sender: null, tab }),
    [tab, write],
  );

  return { filters, tab, setFilter, setTab, clearFilters };
}
