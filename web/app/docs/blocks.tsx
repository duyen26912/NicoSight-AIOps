"use client";

// Khối dựng nội dung trang Tài liệu (G7-06): đoạn văn, mã inline, thẻ bước, tab theo vai trò, bảng, ghi chú, thuật ngữ.
import type { ReactNode } from "react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

/** Đoạn văn thường, 15px cho dễ đọc. */
export function P({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("text-[15px] leading-7 text-foreground/80", className)}>{children}</p>;
}

/** Tên nút, đường dẫn, mã: chữ mono trong khung xám. */
export function C({ children }: { children: ReactNode }) {
  return <code className="rounded-md border bg-muted px-1.5 py-0.5 font-mono text-[13px] text-foreground">{children}</code>;
}

/** Danh sách gạch đầu dòng gọn. */
export function List({ items }: { items: ReactNode[] }) {
  return (
    <ul className="list-disc space-y-1.5 pl-5 text-[15px] leading-7 text-foreground/80 marker:text-muted-foreground">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

/** Thẻ một bước: số + tiêu đề bên trái, pill màn hình bên phải, mô tả bên dưới. */
export function StepCard({ n, title, screen, children }: { n?: number; title: string; screen?: string; children: ReactNode }) {
  return (
    <div className="rounded-xl bg-muted/60 p-4 md:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h4 className="text-base font-semibold text-foreground">
          {n ? `${n}. ` : null}
          {title}
        </h4>
        {screen ? <span className="shrink-0 rounded-full border bg-card px-3 py-0.5 text-sm text-foreground/80">{screen}</span> : null}
      </div>
      <div className="mt-2 text-[15px] leading-7 text-foreground/80">{children}</div>
    </div>
  );
}

export function Steps({ children }: { children: ReactNode }) {
  return <div className="space-y-3">{children}</div>;
}

export interface RoleFlow {
  id: string;
  label: string;
  /** Pill vai trò ở đầu khung tóm tắt. */
  badge: string;
  summary: ReactNode;
  steps: ReactNode;
}

/** Khung lớn có tab theo vai trò (Luồng SRE / Team Lead / Giám khảo), link nhanh bên phải hàng tab. */
export function RoleTabs({ flows, links }: { flows: RoleFlow[]; links?: ReactNode }) {
  return (
    <Tabs defaultValue={flows[0]?.id} className="gap-4 rounded-2xl border bg-card p-4 shadow-xs md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TabsList className="h-11! p-1">
          {flows.map((f) => (
            <TabsTrigger key={f.id} value={f.id} className="px-3.5 text-[15px]">
              {f.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {links ? <div className="flex flex-wrap items-center gap-4 text-sm font-medium">{links}</div> : null}
      </div>
      {flows.map((f) => (
        <TabsContent key={f.id} value={f.id} className="space-y-3">
          <div className="rounded-xl bg-muted/60 p-4 md:p-5">
            <span className="inline-flex rounded-full border bg-card px-3 py-0.5 text-sm text-foreground/80">{f.badge}</span>
            <div className="mt-2 text-[15px] leading-7 text-foreground/80">{f.summary}</div>
          </div>
          {f.steps}
        </TabsContent>
      ))}
    </Tabs>
  );
}

/** Bảng đơn giản; header in hoa theo quy ước bảng của NicoSight. */
export function DocTable({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full text-left text-sm">
        <thead className="border-b bg-muted/50">
          <tr>
            {head.map((h) => (
              <th key={h} className="px-4 py-2.5 text-xs font-semibold tracking-wide whitespace-nowrap text-muted-foreground uppercase">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b align-top last:border-0">
              {row.map((cell, j) => (
                <td key={j} className={cn("px-4 py-2.5 leading-6 text-foreground/80", j === 0 && "font-medium text-foreground")}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Ghi chú nổi bật (lưu ý, giới hạn). */
export function Note({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-l-4 border-l-primary bg-card p-4">
      <p className="text-sm font-semibold text-foreground">{title}</p>
      <div className="mt-1 text-sm leading-6 text-foreground/80">{children}</div>
    </div>
  );
}

/** Danh sách thuật ngữ: tên (mono) + giải thích. */
export function Terms({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="divide-y rounded-xl border bg-card">
      {items.map(([term, def]) => (
        <div key={term} className="grid gap-1 px-4 py-3 sm:grid-cols-[180px_1fr] sm:gap-4">
          <dt className="font-mono text-sm font-semibold text-foreground">{term}</dt>
          <dd className="text-sm leading-6 text-foreground/80">{def}</dd>
        </div>
      ))}
    </dl>
  );
}
