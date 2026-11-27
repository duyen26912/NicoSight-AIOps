"use client";

// Khối bổ sung của Tổng quan (benchmark: PagerDuty Analytics, Langfuse / LangSmith, SAP Fiori Overview Page):
// - TimingCard: MTTR + MTTD-AI so với kỳ trước.
// - AiQualityCard: tỉ lệ High / Medium / Uncertain + tỉ lệ AI không chắc.
// - TriageCard (SRE): hàng đợi cần phân loại New / Diagnosing / Uncertain.
// - DraftsCard (SRE): đề xuất nháp / hết hạn còn gửi duyệt được (từ GET /incidents/{id}).
// Thiếu dữ liệu → "—" / trạng thái rỗng, không bao giờ tự hiện 0.
import { ArrowDownIcon, ArrowRightIcon, ArrowUpIcon, CircleCheckIcon, ClockIcon, HashIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { ConfidenceBadge, ProposalStatusBadge, SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { describeAction, incidentSummary, relativeTime } from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { MetaItem } from "@/components/update-status";
import type { Confidence, Incident, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { formatDuration, submittableProposals, type AiQuality, type Timing } from "./metrics";

function Header({ title, description, action }: { title: string; description: ReactNode; action?: ReactNode }) {
  return (
    <CardHeader>
      <div className="min-w-0">
        <CardTitle className="text-base font-medium">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </div>
      {action ? <CardAction>{action}</CardAction> : null}
    </CardHeader>
  );
}

function ViewAll({ href }: { href: string }) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant: "link", size: "sm" }), "h-auto gap-1 px-0")}>
      Xem tất cả
      <ArrowRightIcon className="size-3.5" aria-hidden />
    </Link>
  );
}

// ---------- Thời gian xử lý ----------

/** Thay đổi so với kỳ trước; với thời gian, GIẢM là tốt (xanh), TĂNG là xấu (đỏ). */
function Delta({ cur, prev }: { cur: number | null; prev: number | null }) {
  if (cur === null || prev === null) return <span className="text-muted-foreground">Chưa có kỳ trước để so</span>;
  const diff = cur - prev;
  if (Math.abs(diff) < 1000) return <span className="text-muted-foreground">Bằng kỳ trước</span>;
  const Icon = diff < 0 ? ArrowDownIcon : ArrowUpIcon;
  return (
    <span className="inline-flex items-center gap-1">
      <span className={cn("inline-flex items-center gap-0.5 font-medium", diff < 0 ? "text-success" : "text-critical")}>
        <Icon className="size-3.5" aria-hidden />
        {formatDuration(Math.abs(diff))}
      </span>
      <span className="text-muted-foreground">so với kỳ trước</span>
    </span>
  );
}

function TimingRow({ label, hint, value, prev, n, unit }: { label: string; hint: string; value: number | null; prev: number | null; n: number; unit: string }) {
  return (
    <div className="space-y-1 py-3 first:pt-0 last:pb-0">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm text-muted-foreground" title={hint}>
          {label}
        </span>
        <span className="text-xs text-muted-foreground tabular-nums">{n ? `${n} ${unit}` : null}</span>
      </div>
      <div className="text-2xl leading-8 font-semibold tracking-tight tabular-nums">{formatDuration(value)}</div>
      <div className="text-xs">
        <Delta cur={value} prev={prev} />
      </div>
    </div>
  );
}

/** MTTR + MTTD-AI so với kỳ trước (PagerDuty Analytics). Thiếu dữ liệu → "—". */
export function TimingCard({ timing, rangePhrase }: { timing: Timing; rangePhrase: string }) {
  return (
    <Card className="gap-3">
      <Header title="Thời gian xử lý" description={`Trung bình ${rangePhrase}`} />
      <CardContent className="divide-y">
        <TimingRow
          label="MTTR"
          hint="Mean time to resolve: trung bình từ lúc mở incident tới khi xử lý xong"
          value={timing.mttrMs}
          prev={timing.prevMttrMs}
          n={timing.resolvedN}
          unit="incident đã xử lý"
        />
        <TimingRow
          label="MTTD-AI"
          hint="Trung bình từ lúc mở incident tới khi AI chẩn đoán xong (sự kiện rca_completed)"
          value={timing.mttdMs}
          prev={timing.prevMttdMs}
          n={timing.diagnosedN}
          unit="đã chẩn đoán"
        />
      </CardContent>
    </Card>
  );
}

// ---------- Chất lượng chẩn đoán AI ----------

const CONFIDENCE_ORDER: Confidence[] = ["high", "medium", "uncertain"];
/** Màu thanh theo đúng màu badge confidence (text-success / text-high / text-muted-foreground). */
const BAR_CLASS: Record<Confidence, string> = { high: "bg-success", medium: "bg-high", uncertain: "bg-muted-foreground/60" };

export function AiQualityCard({ ai, rangePhrase }: { ai: AiQuality; rangePhrase: string }) {
  const pct = (n: number) => (ai.diagnosed ? Math.round((n / ai.diagnosed) * 100) : 0);
  return (
    <Card className="gap-3">
      <Header
        title="Chất lượng chẩn đoán AI"
        description={ai.diagnosed ? `${ai.diagnosed} incident ${rangePhrase}` : `Chưa có chẩn đoán ${rangePhrase}`}
      />
      <CardContent className="space-y-4">
        <div>
          <div className="text-sm text-muted-foreground">Tỉ lệ AI không chắc</div>
          <div className="mt-1 text-2xl leading-8 font-semibold tracking-tight tabular-nums">
            {ai.uncertainRate === null ? "—" : `${Math.round(ai.uncertainRate * 100)}%`}
          </div>
        </div>
        {ai.diagnosed ? (
          <>
            <div className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full bg-muted" role="img" aria-label="Tỉ lệ confidence">
              {CONFIDENCE_ORDER.filter((c) => ai.mix[c] > 0).map((c) => (
                <span key={c} className={cn("h-full", BAR_CLASS[c])} style={{ width: `${(ai.mix[c] / ai.diagnosed) * 100}%` }} />
              ))}
            </div>
            <ul className="space-y-2">
              {CONFIDENCE_ORDER.map((c) => (
                <li key={c} className="flex items-center gap-2 text-sm">
                  <ConfidenceBadge confidence={c} />
                  <span className="flex-1" />
                  <span className="font-medium tabular-nums">{ai.mix[c]}</span>
                  <span className="w-10 text-right font-mono text-xs text-muted-foreground tabular-nums">{pct(ai.mix[c])}%</span>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">Tỉ lệ độ tin cậy Cao / Trung bình / Không chắc hiện khi có incident được AI chẩn đoán trong kỳ.</p>
        )}
      </CardContent>
    </Card>
  );
}

// ---------- Hàng đợi cần phân loại (SRE) ----------

export function TriageCard({ items, now }: { items: Incident[]; now: number }) {
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <div className="min-w-0">
          <CardTitle className="text-base font-medium">Cần SRE phân loại</CardTitle>
          <CardDescription>Incident mới, đang chẩn đoán hoặc AI không chắc</CardDescription>
        </div>
        <CardAction className="self-center">
          <ViewAll href="/incidents" />
        </CardAction>
      </CardHeader>
      <CardContent className="px-0">
        {items.length ? (
          <ul className="divide-y">
            {items.slice(0, 5).map((inc) => (
              <li key={inc.id}>
                <Link
                  href={`/incidents/${encodeURIComponent(inc.id)}`}
                  className="grid items-center gap-x-4 gap-y-1 px-4 py-3 transition-colors outline-none hover:bg-muted/50 focus-visible:bg-muted/50 md:grid-cols-[auto_minmax(0,1fr)_auto]"
                >
                  <SeverityBadge severity={inc.severity} tone="soft" />
                  <div className="min-w-0">
                    <p className="truncate font-medium">{incidentSummary(inc) ?? inc.id}</p>
                    <p className="flex min-w-0 items-center gap-x-3 truncate text-xs text-muted-foreground">
                      <MetaItem icon={HashIcon}>
                        <span className="font-mono">{inc.id}</span>
                      </MetaItem>
                      <MetaItem icon={ClockIcon}>{relativeTime(inc.opened_at, now)}</MetaItem>
                    </p>
                  </div>
                  <StatusBadge status={inc.status} />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState icon={CircleCheckIcon} className="py-8">
            Không có incident nào cần phân loại.
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

// ---------- Bản nháp cần gửi duyệt (SRE) ----------

export function DraftsCard({ candidates, details, ready }: { candidates: Incident[]; details: Record<string, IncidentDetail>; ready: boolean }) {
  const rows = candidates.flatMap((inc) => submittableProposals(details[inc.id]).map((p) => ({ inc, p })));
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <div className="min-w-0">
          <CardTitle className="text-base font-medium">Đề xuất cần gửi duyệt</CardTitle>
          <CardDescription>Bản nháp hoặc đề xuất hết hạn, SRE gửi duyệt trên trang chi tiết</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="px-0">
        {!ready && candidates.length ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">Đang tải đề xuất…</p>
        ) : rows.length ? (
          <ul className="divide-y">
            {rows.map(({ inc, p }) => (
              <li key={p.id}>
                <Link
                  href={`/incidents/${encodeURIComponent(inc.id)}#proposal-${encodeURIComponent(p.id)}`}
                  className="grid items-center gap-x-4 gap-y-1 px-4 py-3 transition-colors outline-none hover:bg-muted/50 focus-visible:bg-muted/50 md:grid-cols-[minmax(0,1fr)_auto]"
                >
                  <div className="min-w-0">
                    <p className="truncate font-mono text-sm font-medium">{describeAction(p)}</p>
                    <p className="flex min-w-0 items-center gap-x-3 truncate text-xs text-muted-foreground">
                      <MetaItem icon={HashIcon}>
                        <span className="font-mono">{inc.id}</span>
                      </MetaItem>
                      <span className="truncate">{incidentSummary(inc) ?? ""}</span>
                    </p>
                  </div>
                  <ProposalStatusBadge status={p.status} />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState icon={CircleCheckIcon} className="py-8">
            Không có đề xuất nào cần gửi duyệt.
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}
