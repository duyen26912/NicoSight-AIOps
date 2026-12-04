// Không đánh dấu "use client": component thuần (không hook) để trang server (app/not-found.tsx) truyền icon được;
// khi được import từ trang client thì tự chạy phía client.
// Trạng thái lỗi dùng chung (spec F7). Ghép từ primitive sẵn có (Card / Button + token destructive), không thêm thư viện.
// - ErrorBanner: lỗi tải lại khi đã có dữ liệu (hoặc chưa có): hiện mã lỗi + thông điệp từ {"error":{code,message}},
//   nút Thử lại, và đánh dấu dữ liệu đang hiển thị là cũ ("stale since hh:mm").
// - ErrorState: khối lỗi thay cả nội dung trang (chưa có dữ liệu nào, hoặc 404).
import { AlertTriangleIcon, RefreshCwIcon, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { formatClock } from "@/components/incident-display";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

/** Không có body lỗi của backend (vd. proxy trả 500 khi backend tắt): api() chỉ đặt code HTTP_<status>. */
function isBareHttpError(error: ApiError): boolean {
  return error.code === `HTTP_${error.status}`;
}

/** Mã hiển thị: mã backend (vd. NOT_FOUND · HTTP 404), mã client (NETWORK_ERROR), hoặc chỉ "HTTP 500" khi không có body. */
export function errorCode(error: ApiError): string {
  if (!error.status) return error.code;
  return isBareHttpError(error) ? `HTTP ${error.status}` : `${error.code} · HTTP ${error.status}`;
}

/** Thông điệp đọc được: dùng message backend; lỗi HTTP trần thì giải thích thay vì lặp lại "HTTP 500". */
export function errorMessage(error: ApiError): string {
  if (!isBareHttpError(error)) return error.message;
  return error.status >= 500 ? "backend không phản hồi hoặc gặp lỗi máy chủ" : "yêu cầu bị từ chối";
}

export function ErrorBanner({
  error,
  what,
  staleSince,
  hasData,
  onRetry,
  retrying,
  className,
}: {
  error: ApiError;
  /** Thứ không tải được, vd. "danh sách incident". */
  what: string;
  /** Lần tải thành công gần nhất (dữ liệu đang hiển thị). */
  staleSince: Date | null;
  hasData: boolean;
  onRetry: () => void;
  retrying?: boolean;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-2.5 text-sm text-destructive",
        className,
      )}
    >
      <AlertTriangleIcon className="size-4 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">
        <p>
          Không tải được {what}: {errorMessage(error)}{" "}
          <code className="rounded bg-destructive/10 px-1 py-0.5 font-mono text-xs">{errorCode(error)}</code>
        </p>
        <p className="text-xs text-destructive/80">
          {hasData
            ? `Đang hiển thị dữ liệu cũ${staleSince ? ` từ ${formatClock(staleSince)}` : ""} — sẽ tự cập nhật khi kết nối lại.`
            : "Chưa có dữ liệu để hiển thị."}
        </p>
      </div>
      <Button variant="outline" size="sm" onClick={onRetry} disabled={retrying} className="bg-card">
        <RefreshCwIcon className={cn(retrying && "animate-spin")} aria-hidden />
        Thử lại
      </Button>
    </div>
  );
}

export function ErrorState({
  icon: Icon = AlertTriangleIcon,
  title,
  description,
  error,
  action,
  className,
}: {
  icon?: LucideIcon;
  title: string;
  description?: ReactNode;
  /** Hiện mã lỗi bên dưới mô tả (bỏ qua với 404 đã có câu riêng). */
  error?: ApiError | null;
  /** Thao tác chính: Thử lại / Về danh sách… */
  action?: ReactNode;
  className?: string;
}) {
  return (
    <Card role="alert" className={cn("max-w-xl gap-3 px-6", className)}>
      <div className="flex items-start gap-3">
        <Icon className="mt-1 size-5 shrink-0 text-destructive" aria-hidden />
        <div className="flex min-w-0 flex-col gap-(--title-gap)">
          <h1 className="text-xl font-semibold">{title}</h1>
          {description ? <p className="text-muted-foreground">{description}</p> : null}
          {error ? <p className="font-mono text-xs text-muted-foreground">{errorCode(error)}</p> : null}
        </div>
      </div>
      {action ? <div className="flex flex-wrap gap-2 pl-8">{action}</div> : null}
    </Card>
  );
}
