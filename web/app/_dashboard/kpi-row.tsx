"use client";

// Hàng 4 thẻ KPI của Tổng quan: một thẻ "đang chọn" nền xanh đặc (mặc định thẻ đầu). Bấm thẻ khác thì thẻ đó
// chuyển sang nền xanh, các thẻ còn lại giữ nguyên; không có hiệu ứng trượt. Bấm lại thẻ đang chọn thì mở danh sách
// đã lọc như trước. Bố cục lưới giữ nguyên (2 cột, màn rộng 4 cột).
import { useState, type ComponentProps } from "react";

import { StatCard } from "@/components/stat-card";
import { cn } from "@/lib/utils";

type KpiProps = Omit<ComponentProps<typeof StatCard>, "active" | "onClick" | "pressed">;

export function KpiRow({ items, className }: { items: KpiProps[]; className?: string }) {
  // Lưu theo nhãn thẻ (không theo vị trí) để thẻ đang chọn không lệch nếu danh sách đổi thứ tự / thêm bớt thẻ;
  // nhãn không còn trong danh sách thì quay về thẻ đầu. Chọn thẻ chỉ đổi nền, không lọc dữ liệu Tổng quan.
  const [activeLabel, setActiveLabel] = useState<string | null>(null);
  const active = items.some((it) => it.label === activeLabel) ? activeLabel : (items[0]?.label ?? null);
  // Thông báo cho trình đọc màn hình khi người dùng đổi thẻ (lần tải đầu không đọc gì).
  const [announce, setAnnounce] = useState("");
  return (
    <section aria-label="Chỉ số chính" className={cn("grid gap-4 sm:grid-cols-2 xl:grid-cols-4", className)}>
      {items.map((item) => (
        <StatCard
          key={item.label}
          {...item}
          active={item.label === active}
          onClick={() => {
            setActiveLabel(item.label);
            setAnnounce(`Đã chọn ${item.label}. Bấm lần nữa để xem danh sách.`);
          }}
        />
      ))}
      {/* Vùng thông báo có sẵn từ lần render đầu (rỗng), nên lần đổi thẻ đầu tiên cũng được đọc;
          role="status" = live region "polite", aria-atomic đọc trọn câu mới. */}
      <p role="status" aria-live="polite" aria-atomic="true" className="sr-only">
        {announce}
      </p>
    </section>
  );
}
