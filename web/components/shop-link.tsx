"use client";

// Nút mở nhanh shop demo (trang chủ Online Boutique) ở top bar: giám khảo tạo sự cố ở /chaos rồi mở shop xem ảnh hưởng
// tới người dùng. URL lấy từ trang Cài đặt (thẻ "Shop demo"); trống = http://<hostname>:30080. Style y hệt nút tour.
import { StoreIcon } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { useShopUrl } from "@/lib/monitoring-settings";
import { cn } from "@/lib/utils";

export function ShopLink() {
  const url = useShopUrl();
  if (!url) return null;
  const label = "Mở shop demo (Online Boutique) ở tab mới";
  return (
    <a
      href={`${url}/`}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={label}
      title={label}
      data-tour="shop-link"
      className={cn(
        buttonVariants({ variant: "ghost", size: "icon-lg" }),
        "size-12 rounded-xl bg-transparent text-sidebar-foreground transition-[background-color,color,transform] duration-150 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground hover:text-primary active:scale-110 dark:hover:bg-sidebar-accent"
      )}
    >
      <StoreIcon className="size-5" aria-hidden />
    </a>
  );
}
