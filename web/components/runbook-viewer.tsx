"use client";

// Drawer xem nội dung runbook (G4-15, dùng chung với G4-13): nhận ID runbook hoặc ID citation
// "rb-02-memory-oom#phan-biet" → tải GET /knowledge/runbooks/{id}, cuộn tới mục sau "#" và tô nền mục đó.
// Link sang runbook khác trong nội dung (rb-06-pod-failure.md) mở ngay trong drawer.
import { BookOpenIcon, FileTextIcon, LoaderCircleIcon, RefreshCwIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { formatDateTime } from "@/components/incident-display";
import { MarkdownLite } from "@/components/markdown-lite";
import { errorCode, errorMessage } from "@/components/states/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api";
import { getRunbook } from "@/lib/knowledge-api";
import type { RunbookDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

function toError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  if (e instanceof TypeError) return new ApiError(0, "NETWORK_ERROR", "Không kết nối được backend");
  return new ApiError(0, "UNKNOWN", e instanceof Error ? e.message : String(e));
}

/** id phần tử DOM của một mục, để cuộn tới từ citation. */
const sectionDomId = (citationId: string) => `runbook-${citationId.replace(/[^\w-]/g, "-")}`;

export function RunbookViewer({
  target,
  onClose,
  onNavigate,
}: {
  /** ID runbook hoặc citation ("rb-02-memory-oom#phan-biet"); null = đóng. */
  target: string | null;
  onClose: () => void;
  /** Mở runbook / mục khác từ link trong nội dung. */
  onNavigate: (target: string) => void;
}) {
  return (
    <Sheet open={target !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="flex w-full flex-col gap-0 p-0 data-[side=right]:sm:max-w-2xl">
        {target ? <RunbookBody key={target.split("#")[0]} target={target} onNavigate={onNavigate} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function RunbookBody({ target, onNavigate }: { target: string; onNavigate: (target: string) => void }) {
  const [detail, setDetail] = useState<RunbookDetail | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const section = target.includes("#") ? target : null;
  const runbookId = target.split("#")[0];

  // Chỉ tải lại khi đổi runbook (đổi mục trong cùng runbook chỉ cuộn).
  useEffect(() => {
    let cancelled = false;
    getRunbook(runbookId)
      .then((d) => {
        if (cancelled) return;
        setDetail(d);
        setError(null);
      })
      .catch((e) => !cancelled && setError(toError(e)));
    return () => {
      cancelled = true;
    };
  }, [runbookId, attempt]);

  useEffect(() => {
    if (!detail || !section) return;
    document.getElementById(sectionDomId(section))?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [detail, section]);

  return (
    <>
      <SheetHeader className="border-b px-5 py-4">
        <SheetTitle className="flex items-center gap-2 pr-8 text-lg font-semibold tracking-tight text-foreground">
          <BookOpenIcon className="size-5 shrink-0 text-primary" aria-hidden />
          {detail?.title ?? "Runbook"}
        </SheetTitle>
        <SheetDescription className="font-mono text-xs">{detail?.source ?? runbookId}</SheetDescription>
      </SheetHeader>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {error ? (
          <div role="alert" className="m-5 space-y-3 rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
            <p>
              Không tải được runbook: {errorMessage(error)} <span className="font-mono text-xs">({errorCode(error)})</span>
            </p>
            <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
              <RefreshCwIcon aria-hidden />
              Thử lại
            </Button>
          </div>
        ) : !detail ? (
          <p className="flex items-center gap-2 p-5 text-sm text-muted-foreground">
            <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />
            Đang tải runbook…
          </p>
        ) : (
          <div className="space-y-5 px-5 py-5">
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <Meta label="Loại lỗi">{detail.fault_type.join(", ") || "—"}</Meta>
              <Meta label="Hành động được phép">{detail.allowed_actions.join(", ") || "—"}</Meta>
              <Meta label="Tín hiệu">{detail.signals.join(", ") || "—"}</Meta>
              <Meta label="Cập nhật">
                {formatDateTime(detail.updated_at)}
                {detail.with_vector ? null : <span className="text-muted-foreground"> (chưa có vector)</span>}
              </Meta>
            </dl>

            {detail.sections.length > 1 ? (
              <nav aria-label="Mục lục runbook" className="flex flex-wrap gap-1.5">
                {detail.sections.map((s) => (
                  <Button
                    key={s.id}
                    variant={section === s.id ? "secondary" : "outline"}
                    size="sm"
                    onClick={() => onNavigate(s.id)}
                  >
                    {s.heading}
                  </Button>
                ))}
              </nav>
            ) : null}

            {detail.intro ? <MarkdownLite source={detail.intro} onRunbookLink={onNavigate} className="text-[15px] leading-7" /> : null}

            {detail.sections.map((s) => (
              <section
                key={s.id}
                id={sectionDomId(s.id)}
                className={cn("scroll-mt-4 space-y-2.5 rounded-lg border bg-card p-4", section === s.id && "border-primary/40 bg-primary/5")}
              >
                <h3 className="flex flex-wrap items-center gap-2 text-base font-semibold tracking-tight text-foreground">
                  <FileTextIcon className="size-4 shrink-0 text-primary" aria-hidden />
                  {s.heading}
                  <Badge variant="outline" className="font-mono text-xs font-normal text-muted-foreground">
                    #{s.section}
                  </Badge>
                </h3>
                <MarkdownLite source={s.body} onRunbookLink={onNavigate} className="text-[15px] leading-7" />
              </section>
            ))}
          </div>
        )}
      </div>
    </>
  );
}

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-sm font-medium text-foreground break-words">{children}</dd>
    </div>
  );
}
