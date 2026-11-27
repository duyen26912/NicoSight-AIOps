"use client";

// Hàng 4 thẻ KPI của Tổng quan: một thẻ "đang chọn" nền xanh đặc (mặc định thẻ đầu). Bấm thẻ khác thì thẻ đó
// chuyển sang nền xanh, các thẻ còn lại giữ nguyên; không có hiệu ứng trượt. Bấm lại thẻ đang chọn thì mở danh sách
// đã lọc như trước. Bố cục lưới giữ nguyên (2 cột, màn rộng 4 cột).
import { useState, type ComponentProps } from "react";

import { StatCard } from "@/components/stat-card";
import { cn } from "@/lib/utils";

type KpiProps = Omit<ComponentProps<typeof StatCard>, "active" | "onClick" | "pressed">;

export function KpiRow({ items, className }: { items: KpiProps[]; className?: string }) {
  const [active, setActive] = useState(0);
  // Thông báo cho trình đọc màn hình khi người dùng đổi thẻ (lần tải đầu không đọc gì).
  const [announce, setAnnounce] = useState("");
  return (
    <section aria-label="Chỉ số chính" className={cn("grid gap-4 sm:grid-cols-2 xl:grid-cols-4", className)}>
      {items.map((item, i) => (
        <StatCard
          key={item.label}
          {...item}
          active={i === active}
          onClick={() => {
            setActive(i);
            setAnnounce(`Đã chọn ${item.label}. Bấm lần nữa để xem danh sách.`);
          }}
        />
      ))}
      <p className="sr-only" aria-live="polite">
        {announce}
      </p>
    </section>
  );
}
