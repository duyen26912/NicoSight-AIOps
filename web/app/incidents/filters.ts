"use client";

// Bộ lọc màn danh sách incident (MVP-11, wireframe §2.3): tìm kiếm · mức độ · service · thời gian · trạng thái.
// Mọi bộ lọc nằm trên URL (?q=&severity=&service=&range=&status=) để gửi link vẫn giữ đúng bộ lọc.
// Lọc ở client trên danh sách đã tải (GET /incidents trả đủ), không gọi thêm API.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import type { Incident, IncidentStatus, Severity } from "@/lib/types";

import { incidentSummary } from "./[id]/display";

/** Thứ tự nút lọc theo vòng đời incident. */
export const STATUS_ORDER: IncidentStatus[] = [
  "new",
  "diagnosing",
  "uncertain",
  "awaiting_approval",
  "executing",
  "resolved",
  "rejected",
  "expired",
  "failed",
];

export const SEVERITY_ORDER: Severity[] = ["critical", "error", "warning", "info"];

export const RANGES = {
  "1h": { label: "1 giờ qua", ms: 60 * 60 * 1000 },
  "24h": { label: "24 giờ qua", ms: 24 * 60 * 60 * 1000 },
  "7d": { label: "7 ngày qua", ms: 7 * 24 * 60 * 60 * 1000 },
} as const;
export type RangeKey = keyof typeof RANGES;

export interface Filters {
  q: string;
  severity: Severity | null;
  service: string | null;
  range: RangeKey | null;
  status: IncidentStatus | null;
}

type FilterKey = keyof Filters;

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

export function useFilters(): {
  filters: Filters;
  setFilter: <K extends FilterKey>(key: K, value: Filters[K]) => void;
  clearFilters: () => void;
} {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const filters = useMemo<Filters>(
    () => ({
      q: params.get("q") ?? "",
      severity: pick(params.get("severity"), SEVERITY_ORDER),
      service: params.get("service") || null,
      range: pick(params.get("range"), Object.keys(RANGES) as RangeKey[]),
      status: pick(params.get("status"), STATUS_ORDER),
    }),
    [params],
  );

  const setFilter = useCallback(
    <K extends FilterKey>(key: K, value: Filters[K]) => {
      const next = new URLSearchParams(params.toString());
      if (value) next.set(key, String(value));
      else next.delete(key);
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const clearFilters = useCallback(() => router.replace(pathname, { scroll: false }), [pathname, router]);

  return { filters, setFilter, clearFilters };
}

/** Khớp ô tìm kiếm: mã incident, service (nghi phạm + bị ảnh hưởng), tên alert lúc mở incident. */
function matchesQuery(inc: Incident, q: string): boolean {
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  const haystack = [inc.id, inc.root_cause ?? "", ...inc.services, incidentSummary(inc) ?? ""];
  return haystack.some((s) => s.toLowerCase().includes(needle));
}

/** Áp mọi bộ lọc TRỪ trạng thái — để nút trạng thái đếm đúng trên tập đã lọc. */
export function applyBaseFilters(incidents: Incident[], f: Filters, nowMs = Date.now()): Incident[] {
  return incidents.filter(
    (inc) =>
      matchesQuery(inc, f.q) &&
      (!f.severity || inc.severity === f.severity) &&
      (!f.service || inc.root_cause === f.service || inc.services.includes(f.service)) &&
      (!f.range || Date.parse(inc.opened_at) >= nowMs - RANGES[f.range].ms),
  );
}

/** Danh sách service để chọn trong bộ lọc, lấy từ dữ liệu thật. */
export function serviceOptions(incidents: Incident[]): string[] {
  const all = new Set<string>();
  for (const inc of incidents) {
    if (inc.root_cause) all.add(inc.root_cause);
    for (const s of inc.services) all.add(s);
  }
  return [...all].sort();
}

export function hasActiveFilters(f: Filters): boolean {
  return Boolean(f.q || f.severity || f.service || f.range || f.status);
}
