"use client";

// Hàng bộ lọc trang Phê duyệt (G5-41): cùng ô chọn với danh sách incident (Field / FilterSelect).
import { XIcon } from "lucide-react";

import { AUDIT_FILTER_GRID } from "@/app/audit/audit-filter-bar";
import { Field, FilterSelect } from "@/app/incidents/filter-bar";
import { SEVERITY_ORDER } from "@/app/incidents/filters";
import { PROPOSAL_STATUS_LABEL, SEVERITY_FULL } from "@/components/incident-display";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { hasActiveFilters, IMPACT_LABEL, IMPACTS, LISTED_STATUSES, TAB_LABEL, type ApprovalFilters, type ListedStatus } from "./data";

const ALL = "all";

/** Nhãn ô lọc Trạng thái: hai trạng thái trùng tên tab dùng tên tab; còn lại là kết quả thực thi sau khi duyệt. */
const STATUS_OPTION: Record<ListedStatus, string> = {
  pending: TAB_LABEL.pending,
  executing: PROPOSAL_STATUS_LABEL.executing,
  executed: PROPOSAL_STATUS_LABEL.executed,
  rolled_back: PROPOSAL_STATUS_LABEL.rolled_back,
  escalated: PROPOSAL_STATUS_LABEL.escalated,
  rejected: TAB_LABEL.rejected,
};

/** Giá trị đang chọn có thể không còn trong dữ liệu (link cũ): vẫn giữ để ô hiện đúng nhãn. */
const plain = (values: string[], selected: string | null) =>
  (selected && !values.includes(selected) ? [selected, ...values] : values).map((v) => ({ value: v, label: v }));

export function ApprovalFilterBar({
  filters,
  services,
  senders,
  setFilter,
  clearFilters,
}: {
  filters: ApprovalFilters;
  services: string[];
  senders: string[];
  setFilter: <K extends keyof ApprovalFilters>(key: K, value: ApprovalFilters[K]) => void;
  clearFilters: () => void;
}) {
  const select = <K extends Exclude<keyof ApprovalFilters, "q">>(
    key: K,
    label: string,
    items: { value: string; label: string }[],
  ) => (
    <Field label={label}>
      <FilterSelect
        items={[{ value: ALL, label: "Tất cả" }, ...items]}
        value={filters[key] ?? ALL}
        onChange={(v) => setFilter(key, (v === ALL ? null : v) as ApprovalFilters[K])}
        ariaLabel={`Lọc theo ${label.toLowerCase()}`}
      />
    </Field>
  );

  return (
    <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:items-end", AUDIT_FILTER_GRID)}>
      {select("severity", "Mức độ", SEVERITY_ORDER.map((s) => ({ value: s, label: SEVERITY_FULL[s] })))}
      {select("impact", "Tác động", IMPACTS.map((i) => ({ value: i, label: IMPACT_LABEL[i] })))}
      {select("service", "Service", plain(services, filters.service))}
      {select("status", "Trạng thái", LISTED_STATUSES.map((s) => ({ value: s, label: STATUS_OPTION[s] })))}
      {select("sender", "Người gửi", plain(senders, filters.sender))}
      <Button
        variant="ghost"
        onClick={clearFilters}
        disabled={!hasActiveFilters(filters)}
        className={cn(
          "col-span-2 h-9 self-end justify-self-start md:col-span-3 xl:col-span-1 xl:col-start-7 xl:-ml-3",
          hasActiveFilters(filters)
            ? "text-destructive hover:bg-destructive/10 hover:text-destructive"
            : "text-muted-foreground",
        )}
      >
        <XIcon />
        Xoá bộ lọc
      </Button>
    </div>
  );
}
