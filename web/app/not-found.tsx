// Trang 404 cho đường dẫn không tồn tại (spec F7): cùng kiểu với trạng thái lỗi của app, kèm lối về.
// Thay trang 404 mặc định không theo design system của Next.js.
import { ArrowLeftIcon, SearchXIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { ErrorState } from "@/components/states/error-state";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = { title: "Không tìm thấy trang · ITOPS-03" };

export default function NotFound() {
  return (
    <main className="flex-1 p-4 md:p-6 lg:p-8">
      <ErrorState
        icon={SearchXIcon}
        title="Không tìm thấy trang"
        description="Đường dẫn không tồn tại hoặc đã bị đổi."
        action={
          <>
            <Link href="/dashboard" className={buttonVariants({ variant: "outline" })}>
              <ArrowLeftIcon aria-hidden />
              Về Tổng quan
            </Link>
            <Link href="/incidents" className={buttonVariants({ variant: "ghost" })}>
              Danh sách incident
            </Link>
          </>
        }
      />
    </main>
  );
}
