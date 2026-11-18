"use client";

// Bộ lọc màn Audit log (MVP-16): tìm kiếm · thời gian · actor · hành động · loại resource · kết quả.
// Giữ trên URL (?q=&range=&actor=&action=&resource=&outcome=) như MVP-11; lọc ở client trên bản ghi đã tải.
import { usePathname, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import type { AuditRecord } from "@/lib/types";

import { RANGES, type RangeKey } from "../incidents/filters";
import {
  actionLabel,
  OUTCOME_ORDER,
  reasonOf,
  RESOURCE_ORDER,
  resourceType,
  type AuditOutcome,
  type ResourceType,
} from "./display";

export interface AuditFilters {
  q: string;
  range: RangeKey | null;
  actor: string | null;
  action: string | null;
  resource: ResourceType | null;
  outcome: AuditOutcome | null;
}

type FilterKey = keyof AuditFilters;

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | null {
  return value && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

export function useAuditFilters(): {
  filters: AuditFilters;
  setFilter: <K extends FilterKey>(key: K, value: AuditFilters[K]) => void;
  clearFilters: () => void;
} {
  const pathname = usePathname();
  const params = useSearchParams();

  const filters = useMemo<AuditFilters>(
    () => ({
      q: params.get("q") ?? "",
      range: pick(params.get("range"), Object.keys(RANGES) as RangeKey[]),
      actor: params.get("actor") || null,
      action: params.get("action") || null,
      resource: pick(params.get("resource"), RESOURCE_ORDER),
      outcome: pick(params.get("outcome"), OUTCOME_ORDER),
    }),
    [params],
  );

  // Đọc window.location lúc gọi để hai bộ lọc đổi sát nhau không ghi đè nhau (xem incidents/filters.ts).
  const setFilter = useCallback(
    <K extends FilterKey>(key: K, value: AuditFilters[K]) => {
      const next = new URLSearchParams(window.location.search);
      if (value) next.set(key, String(value));
      else next.delete(key);
      const qs = next.toString();
      window.history.replaceState(null, "", qs ? `${pathname}?${qs}` : pathname);
    },
    [pathname],
  );

  const clearFilters = useCallback(() => window.history.replaceState(null, "", pathname), [pathname]);

  return { filters, setFilter, clearFilters };
}

/** Khớp ô tìm kiếm: id bản ghi (#12 hoặc 12), actor, action (mã + nhãn), target, lý do, giá trị trong detail. */
function matchesQuery(r: AuditRecord, q: string): boolean {
  const needle = q.trim().toLowerCase().replace(/^#/, "");
  if (!needle) return true;
  const haystack = [
    String(r.id),
    r.actor,
    r.action,
    actionLabel(r.action),
    r.target ?? "",
    reasonOf(r) ?? "",
    ...Object.values(r.detail).filter((v): v is string => typeof v === "string"),
  ];
  return haystack.some((s) => s.toLowerCase().includes(needle));
}

export function applyAuditFilters(records: AuditRecord[], f: AuditFilters, nowMs = Date.now()): AuditRecord[] {
  return records.filter(
    (r) =>
      matchesQuery(r, f.q) &&
      (!f.range || Date.parse(r.at) >= nowMs - RANGES[f.range].ms) &&
      (!f.actor || r.actor === f.actor) &&
      (!f.action || r.action === f.action) &&
      (!f.resource || resourceType(r) === f.resource) &&
      (!f.outcome || r.outcome === f.outcome),
  );
}

/** Giá trị cho dropdown Actor / Hành động, lấy từ dữ liệu thật. */
export function distinctValues(records: AuditRecord[], key: "actor" | "action"): string[] {
  return [...new Set(records.map((r) => r[key]))].sort();
}

export function hasActiveFilters(f: AuditFilters): boolean {
  return Boolean(f.q || f.range || f.actor || f.action || f.resource || f.outcome);
}
