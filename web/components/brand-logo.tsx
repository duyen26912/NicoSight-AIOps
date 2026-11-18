// Logo NicoSight — dùng nguyên file ảnh gốc (public/brand), giữ tỷ lệ; không vẽ lại.
//  - nicosight-logo.png: logo chữ (ảnh 2, chỉ cắt lề trắng) — khi có đủ chỗ ngang.
//  - nicosight-mark.png: biểu tượng (ảnh 1, nền trong suốt) — sidebar thu gọn, mobile, favicon.
import Image from "next/image";

import { cn } from "@/lib/utils";

export function BrandWordmark({ className, priority }: { className?: string; priority?: boolean }) {
  return (
    <Image
      src="/brand/nicosight-logo.png"
      alt="NicoSight"
      width={2384}
      height={695}
      priority={priority}
      unoptimized // giữ nguyên chất lượng file gốc, không phụ thuộc image optimizer khi chạy standalone
      className={cn("h-9 w-auto", className)}
    />
  );
}

export function BrandMark({ className, priority }: { className?: string; priority?: boolean }) {
  return (
    <Image
      src="/brand/nicosight-mark.png"
      alt="NicoSight"
      width={1024}
      height={1024}
      priority={priority}
      unoptimized // giữ nguyên chất lượng file gốc, không phụ thuộc image optimizer khi chạy standalone
      className={cn("size-8", className)}
    />
  );
}
