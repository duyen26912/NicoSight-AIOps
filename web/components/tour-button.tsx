"use client";

// Nút mở lại tour chính (làm quen toàn app) ở top bar. Style y hệt nút đổi sáng / tối và chuông thông báo.
// Chỉ hiện từ md trở lên: tour chính làm nổi các mục sidebar (mobile ẩn sidebar) và top bar mobile không đủ chỗ;
// trên mobile vẫn mở lại được ở Cài đặt.
import { CompassIcon } from "lucide-react";

import { useProductTour } from "@/components/product-tour";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function TourButton() {
  const { start } = useProductTour();
  const label = "Xem lại hướng dẫn sử dụng";
  return (
    <button
      type="button"
      onClick={() => start("main")}
      aria-label={label}
      title={label}
      className={cn(
        buttonVariants({ variant: "ghost", size: "icon-lg" }),
        "hidden size-12 rounded-xl md:inline-flex bg-transparent text-sidebar-foreground transition-[background-color,color,transform] duration-150 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground active:scale-110 dark:hover:bg-sidebar-accent"
      )}
    >
      <CompassIcon className="size-5" aria-hidden />
    </button>
  );
}
