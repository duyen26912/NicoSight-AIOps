import { ChevronDownIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { MarkdownLite } from "@/components/markdown-lite";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { USE_MOCKS } from "@/lib/auth";
import { NAV_VI } from "@/lib/i18n";
import mockChangelog from "@/lib/mocks/changelog.json";
import type { ChangelogEntry } from "@/lib/types";
import { MOCK_RELEASE_VERSION, type VersionInfo } from "@/lib/version";

/** Bảng "Phiên bản": bản đang chạy + lịch sử thay đổi. Mở từ menu Tài khoản ở cuối sidebar (G5-40). */
export function ChangelogDrawer({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [entries, setEntries] = useState<ChangelogEntry[] | null>(USE_MOCKS ? mockChangelog : null);
  const [error, setError] = useState(false);
  const [version, setVersion] = useState<string | undefined>(USE_MOCKS ? MOCK_RELEASE_VERSION : undefined);
  const loading = entries === null && !error;

  // Chỉ gọi API khi mở bảng lần đầu (hoặc sau khi lỗi: đóng rồi mở lại, bấm Thử lại). Hai effect riêng để
  // kết quả của API này về trước không làm gọi lại API kia.
  useEffect(() => {
    if (!open || version) return;
    void api<VersionInfo>("/version").then((info) => setVersion(info.version), () => undefined);
  }, [open, version]);
  useEffect(() => {
    if (!open || error || entries) return;
    void api<ChangelogEntry[]>("/changelog").then(setEntries, () => setError(true));
  }, [open, error, entries]);

  const latest = entries?.find((entry) => entry.date !== null) ?? entries?.[0];

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        if (!next) setError(false);
        onOpenChange(next);
      }}
    >
      <SheetContent className="gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        <SheetHeader className="shrink-0 border-b px-5 py-5 pr-12 sm:px-6">
          <SheetTitle className="text-lg font-semibold">{NAV_VI.version}</SheetTitle>
          <SheetDescription>
            Lịch sử thay đổi qua các phiên bản NicoSight
            {version ? <span className="block">Đang chạy: <span className="font-mono text-foreground">{version}</span></span> : null}
          </SheetDescription>
        </SheetHeader>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-5 sm:px-6">
          {loading ? (
            <div role="status">
              <span className="sr-only">Đang tải lịch sử phát hành</span>
              <Skeleton className="h-36 rounded-xl" />
            </div>
          ) : error ? (
            <div className="space-y-3">
              <p role="alert" className="text-muted-foreground">Không tải được lịch sử phát hành.</p>
              <Button variant="outline" size="sm" onClick={() => setError(false)}>Thử lại</Button>
            </div>
          ) : entries?.length ? entries.map((entry) => (
            <details
              key={entry.version}
              open={entry.version === latest?.version}
              className="group overflow-hidden rounded-xl border bg-card"
            >
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
                <span className={entry.date ? "font-mono font-semibold" : "font-medium"}>{entry.version}</span>
                {entry.date && (
                  <time dateTime={entry.date} className="text-xs text-muted-foreground">
                    {entry.date.split("-").reverse().join("/")}
                  </time>
                )}
                {entry.date && entry.version === version && (
                  <Badge variant="secondary" className="bg-success/15 text-success">Đang chạy</Badge>
                )}
                <ChevronDownIcon className="ml-auto size-4 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden />
              </summary>
              <MarkdownLite source={entry.markdown} className="border-t px-4 py-4" />
            </details>
          )) : (
            <p className="text-muted-foreground">Chưa có lịch sử phát hành.</p>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
