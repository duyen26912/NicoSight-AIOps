"use client";

// Bộ lọc màn danh sách incident (MVP-11, wireframe §2.3): hàng Mức độ + Service + Thời gian + Trạng thái + IC +
// Post-mortem (G6-10) + Xoá bộ lọc (nhãn trên, ô chọn dưới). Ô tìm kiếm `IncidentSearch` nằm ở đầu thẻ, bên phải tiêu đề.
import { SearchIcon, XIcon } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";

import { REVIEW_STATUS_LABEL, SEVERITY_FULL, STATUS_LABEL } from "@/components/incident-display";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { IncidentStatus, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

import {
  COMMANDER_FILTERS,
  hasActiveFilters,
  RANGES,
  REVIEW_ORDER,
  SEVERITY_ORDER,
  STATUS_ORDER,
  type CommanderFilter,
  type Filters,
  type RangeKey,
  type ReviewFilter,
} from "./filters";

const ALL = "all";

/**
 * Lưới cột dùng chung cho đầu thẻ và hàng bộ lọc (màn ≥ xl, vì có sidebar):
 *   Mức độ 10rem · Service 12.5rem · Thời gian 10rem · Trạng thái 12.5rem · IC 11rem · Post-mortem 11rem · khoảng trống
 *   giãn · cột cuối 20rem.
 * Cột cuối chứa "Xoá bộ lọc" (hàng lọc) và ô tìm kiếm (đầu thẻ): mép trái ô tìm kiếm thẳng với dấu ✕.
 * Màn hẹp hơn tổng chiều rộng: các cột co đều nhưng Mức độ = Thời gian, Service = Trạng thái vẫn bằng nhau.
 */
export const FILTER_GRID =
  "xl:grid-cols-[minmax(0,10rem)_minmax(0,12.5rem)_minmax(0,10rem)_minmax(0,12.5rem)_minmax(0,11rem)_minmax(0,11rem)_minmax(1.5rem,1fr)_minmax(14rem,20rem)]";
const SEARCH_DEBOUNCE_MS = 250;

interface FilterBarProps {
  filters: Filters;
  services: string[];
  setFilter: <K extends keyof Filters>(key: K, value: Filters[K]) => void;
  clearFilters: () => void;
}

export function FilterBar({ filters, services, setFilter, clearFilters }: FilterBarProps) {
  const severityItems = [
    { value: ALL, label: "Tất cả" },
    ...SEVERITY_ORDER.map((s) => ({ value: s, label: SEVERITY_FULL[s] })),
  ];
  // Service đang chọn có thể không còn trong dữ liệu (link cũ) — vẫn giữ trong danh sách để hiện đúng nhãn.
  const serviceList = filters.service && !services.includes(filters.service) ? [filters.service, ...services] : services;
  const serviceItems = [{ value: ALL, label: "Tất cả" }, ...serviceList.map((s) => ({ value: s, label: s }))];
  const rangeItems = [
    { value: ALL, label: "Tất cả" },
    ...(Object.keys(RANGES) as RangeKey[]).map((r) => ({ value: r, label: RANGES[r].label })),
  ];
  const statusItems = [{ value: ALL, label: "Tất cả" }, ...STATUS_ORDER.map((s) => ({ value: s, label: STATUS_LABEL[s] }))];
  const icItems = [
    { value: ALL, label: "Tất cả" },
    ...(Object.keys(COMMANDER_FILTERS) as CommanderFilter[]).map((k) => ({ value: k, label: COMMANDER_FILTERS[k] })),
  ];
  const reviewItems = [{ value: ALL, label: "Tất cả" }, ...REVIEW_ORDER.map((r) => ({ value: r, label: REVIEW_STATUS_LABEL[r] }))];

  return (
    <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-4 xl:items-end", FILTER_GRID)}>
      <Field label="Mức độ">
        <FilterSelect
          items={severityItems}
          value={filters.severity ?? ALL}
          onChange={(v) => setFilter("severity", v === ALL ? null : (v as Severity))}
          ariaLabel="Lọc theo mức độ"
        />
      </Field>

      <Field label="Service">
        <FilterSelect
          items={serviceItems}
          value={filters.service ?? ALL}
          onChange={(v) => setFilter("service", v === ALL ? null : v)}
          ariaLabel="Lọc theo service"
        />
      </Field>

      <Field label="Thời gian">
        <FilterSelect
          items={rangeItems}
          value={filters.range ?? ALL}
          onChange={(v) => setFilter("range", v === ALL ? null : (v as RangeKey))}
          ariaLabel="Lọc theo thời gian mở"
        />
      </Field>

      <Field label="Trạng thái">
        <FilterSelect
          items={statusItems}
          value={filters.status ?? ALL}
          onChange={(v) => setFilter("status", v === ALL ? null : (v as IncidentStatus))}
          ariaLabel="Lọc theo trạng thái"
        />
      </Field>

      <Field label="Incident Commander">
        <FilterSelect
          items={icItems}
          value={filters.ic ?? ALL}
          onChange={(v) => setFilter("ic", v === ALL ? null : (v as CommanderFilter))}
          ariaLabel="Lọc theo Incident Commander"
        />
      </Field>

      <Field label="Post-mortem">
        <FilterSelect
          items={reviewItems}
          value={filters.review ?? ALL}
          onChange={(v) => setFilter("review", v === ALL ? null : (v as ReviewFilter))}
          ariaLabel="Lọc theo review post-mortem"
        />
      </Field>

      <Button
        variant="ghost"
        onClick={clearFilters}
        disabled={!hasActiveFilters(filters)}
        className={cn(
          "col-span-2 h-9 justify-self-start md:col-span-4 xl:col-span-1 xl:col-start-8 xl:-ml-3",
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

// div (không phải <label>): bấm nhãn không được mở / đóng Select lần nữa; mỗi ô tự có aria-label.
// Dùng chung với màn Audit log (MVP-16).
export function Field({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      {children}
    </div>
  );
}

export function FilterSelect({
  items,
  value,
  onChange,
  ariaLabel,
}: {
  items: { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
  ariaLabel: string;
}) {
  return (
    <Select items={items} value={value} onValueChange={(v) => onChange((v as string | null) ?? ALL)}>
      <SelectTrigger className="w-full bg-card" aria-label={ariaLabel}>
        <SelectValue />
      </SelectTrigger>
      {/* Mở danh sách ngay dưới ô (mặc định base-ui đặt mục đang chọn đè lên ô). */}
      <SelectContent alignItemWithTrigger={false} align="start">
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Ô tìm kiếm ở đầu thẻ: gõ thì lọc sau 250ms (không đẩy URL mỗi phím); phím "/" để nhảy vào ô. */
export function IncidentSearch({
  value,
  onChange,
  ariaLabel = "Tìm incident",
  placeholder = "Mã incident, service, tên alert…",
}: {
  value: string;
  onChange: (q: string) => void;
  ariaLabel?: string;
  placeholder?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [text, setText] = useState(value);
  const [synced, setSynced] = useState(value);
  // Giá trị chính ô này vừa đẩy lên URL. URL đổi về đúng giá trị đó là do mình gõ → không ghi đè ô nhập
  // (nếu không, chữ gõ thêm trong lúc URL đang cập nhật sẽ bị mất).
  const [pushed, setPushed] = useState(value);
  // URL đổi từ ngoài (Xoá bộ lọc, mở link) → cập nhật ô nhập ngay lúc render, không qua effect.
  if (value !== synced) {
    setSynced(value);
    if (value !== pushed) {
      setText(value);
      setPushed(value);
    }
  }

  const push = (q: string) => {
    setPushed(q);
    onChange(q);
  };
  // Đọc onChange mới nhất mà không đưa vào deps: mỗi lần poll 3 giây re-render không làm debounce đếm lại.
  const pushLatest = useEffectEvent(push);

  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => pushLatest(text), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [text, value]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target?.closest("input, textarea, select, [contenteditable=true]");
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="relative">
      <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        ref={inputRef}
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setText("");
            push("");
          }
        }}
        aria-label={ariaLabel}
        placeholder={placeholder}
        className="h-9 bg-card pr-8 pl-8"
      />
      <kbd className="pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 rounded border bg-muted px-1.5 font-mono text-xs text-muted-foreground">
        /
      </kbd>
    </div>
  );
}
