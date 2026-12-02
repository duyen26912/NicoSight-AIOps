// Dòng trạng thái bảo mật dùng chung cho dữ liệu audit: ổ khóa + "Chỉ đọc  Không thể chỉnh sửa hoặc xóa".
// Một nơi duy nhất giữ nội dung và kiểu chữ để mọi chỗ hiển thị giống nhau (chữ phụ xám xanh, icon cùng màu).
import { LockIcon } from "lucide-react";

import { cn } from "@/lib/utils";

/** Khung một hàng: icon và chữ giữa theo chiều dọc, khoảng cách đều. */
export const READ_ONLY_CLASS = "flex items-center gap-2 text-sm text-muted-foreground";

/** Ruột của dòng (icon + chữ) để nhét vào phần tử đã có sẵn, vd. SheetDescription cần giữ vai trò mô tả. */
export function ReadOnlyContent() {
  return (
    <>
      <LockIcon className="size-3.5 shrink-0" aria-hidden />
      <span>Chỉ đọc</span>
      <span>Không thể chỉnh sửa hoặc xóa</span>
    </>
  );
}

export function ReadOnlyNotice({ className }: { className?: string }) {
  return (
    <p className={cn(READ_ONLY_CLASS, className)}>
      <ReadOnlyContent />
    </p>
  );
}
