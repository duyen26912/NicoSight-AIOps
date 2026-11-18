"use client";

// Hàng bộ lọc màn Audit log (MVP-16): Thời gian · Actor · Hành động · Loại resource · Kết quả · Xoá bộ lọc.
// Dùng lại Field / FilterSelect của MVP-11 để giao diện đồng bộ với màn incident.
import { XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { Field, FilterSelect } from "../incidents/filter-bar";
import { RANGES, type RangeKey } from "../incidents/filters";
import {
  actionLabel,
  OUTCOME_LABEL,
  OUTCOME_ORDER,
  RESOURCE_LABEL,
  RESOURCE_ORDER,
  type AuditOutcome,
  type ResourceType,
} from "./display";
import { hasActiveFilters, type AuditFilters } from "./filters";

const ALL = "all";

/**
 * Lưới cột dùng chung cho đầu thẻ và hàng bộ lọc (≥ xl, vì có sidebar): 5 ô lọc + cột cuối (tìm kiếm / Xoá bộ lọc),
 * cột cuối tối thiểu 10rem để ô tìm kiếm không bị bóp.
 */
export const AUDIT_FILTER_GRID = "xl:grid-cols-[8rem_8rem_9.5rem_8.5rem_8rem_minmax(10rem,1fr)]";

interface Props {
  filters: AuditFilters;
  actors: string[];
  actions: string[];
  setFilter: <K extends keyof AuditFilters>(key: K, value: AuditFilters[K]) => void;
  clearFilters: () => void;
}

/** Giá trị đang chọn có thể không còn trong dữ liệu (link cũ): vẫn giữ trong danh sách để hiện đúng nhãn. */
function withSelected(values: string[], selected: string | null): string[] {
  return selected && !values.includes(selected) ? [selected, ...values] : values;
}

export function AuditFilterBar({ filters, actors, actions, setFilter, clearFilters }: Props) {
  const all = { value: ALL, label: "Tất cả" };
  const rangeItems = [all, ...(Object.keys(RANGES) as RangeKey[]).map((r) => ({ value: r, label: RANGES[r].label }))];
  const actorItems = [all, ...withSelected(actors, filters.actor).map((a) => ({ value: a, label: a }))];
  const actionItems = [all, ...withSelected(actions, filters.action).map((a) => ({ value: a, label: actionLabel(a) }))];
  const resourceItems = [all, ...RESOURCE_ORDER.map((r) => ({ value: r, label: RESOURCE_LABEL[r] }))];
  const outcomeItems = [all, ...OUTCOME_ORDER.map((o) => ({ value: o, label: OUTCOME_LABEL[o] }))];

  return (
    <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:items-end", AUDIT_FILTER_GRID)}>
      <Field label="Thời gian">
        <FilterSelect
          items={rangeItems}
          value={filters.range ?? ALL}
          onChange={(v) => setFilter("range", v === ALL ? null : (v as RangeKey))}
          ariaLabel="Lọc theo thời gian"
        />
      </Field>
      <Field label="Actor">
        <FilterSelect
          items={actorItems}
          value={filters.actor ?? ALL}
          onChange={(v) => setFilter("actor", v === ALL ? null : v)}
          ariaLabel="Lọc theo actor"
        />
      </Field>
      <Field label="Hành động">
        <FilterSelect
          items={actionItems}
          value={filters.action ?? ALL}
          onChange={(v) => setFilter("action", v === ALL ? null : v)}
          ariaLabel="Lọc theo hành động"
        />
      </Field>
      <Field label="Loại resource">
        <FilterSelect
          items={resourceItems}
          value={filters.resource ?? ALL}
          onChange={(v) => setFilter("resource", v === ALL ? null : (v as ResourceType))}
          ariaLabel="Lọc theo loại resource"
        />
      </Field>
      <Field label="Kết quả">
        <FilterSelect
          items={outcomeItems}
          value={filters.outcome ?? ALL}
          onChange={(v) => setFilter("outcome", v === ALL ? null : (v as AuditOutcome))}
          ariaLabel="Lọc theo kết quả"
        />
      </Field>
      <Button
        variant="ghost"
        size="sm"
        onClick={clearFilters}
        disabled={!hasActiveFilters(filters)}
        className="col-span-2 justify-self-start md:col-span-3 xl:col-span-1 xl:mb-0.5"
      >
        <XIcon />
        Xoá bộ lọc
      </Button>
    </div>
  );
}
