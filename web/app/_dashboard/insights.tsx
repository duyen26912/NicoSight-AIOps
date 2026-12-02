"use client";

// Khối bổ sung của Tổng quan (benchmark: PagerDuty Analytics, Langfuse / LangSmith, SAP Fiori Overview Page):
// - TimingCard: MTTR + MTTD-AI so với kỳ trước.
// - AiQualityCard: tỉ lệ High / Medium / Uncertain + tỉ lệ AI không chắc.
// - SreWorkCard (SRE): "Công việc cần xử lý", hai tab Cần phân loại (New / Diagnosing / Uncertain) và Đề xuất cần gửi duyệt.
// Thiếu dữ liệu → "—" / trạng thái rỗng, không bao giờ tự hiện 0.
import { ArrowDownIcon, ArrowRightIcon, ArrowUpIcon, CircleCheckIcon, ClockIcon } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { ConfidenceBadge, ProposalStatusBadge, SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { describeAction, incidentSummary, needsHumanAction, relativeTime } from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem } from "@/components/update-status";
import type { Confidence, Incident, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { formatDuration, submittableProposals, type AiQuality, type Timing } from "./metrics";

function Header({ title, description, action }: { title: string; description: ReactNode; action?: ReactNode }) {
  return (
    <CardHeader>
      <div className="row-span-2 min-w-0 space-y-1">
        <CardTitle className="text-base font-semibold">{title}</CardTitle>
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
      <div className="text-3xl leading-9 font-semibold tracking-tight tabular-nums">{formatDuration(value)}</div>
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
      {/* Ngang như Phân bố trạng thái: số lớn bên trái, tỉ lệ từng mức bên phải, thanh tỉ lệ (dày 14px) dưới cùng.
          Khung cao 155px = vị trí mép dưới donut card bên cạnh (donut 152px căn giữa danh sách trạng thái cao ~157px),
          hai card cùng hàng, cùng chiều cao header → mép dưới thanh ngang mép dưới donut. */}
      <CardContent>
        <div className="flex h-[155px] flex-col">
          {/* flex-1: hàng trên chiếm hết phần còn lại phía trên thanh; danh sách mức độ căn giữa theo chiều dọc
              trong khoảng đó (giữa đầu card và thanh tỉ lệ), số "Tỉ lệ AI không chắc" vẫn ở trên cùng. */}
          <div className="flex flex-1 items-start gap-5">
            <div className="shrink-0">
              <div className="text-[13px] whitespace-nowrap text-muted-foreground">Tỉ lệ AI không chắc</div>
              <div className="mt-1 text-3xl leading-9 font-semibold tracking-tight tabular-nums">
                {ai.uncertainRate === null ? "—" : `${Math.round(ai.uncertainRate * 100)}%`}
              </div>
            </div>
            {ai.diagnosed ? (
              <ul className="min-w-0 flex-1 space-y-2 self-center">
                {CONFIDENCE_ORDER.map((c) => (
                  <li key={c} className="flex items-center gap-2 text-[13px]">
                    <ConfidenceBadge confidence={c} />
                    <span className="flex-1" />
                    <span className="font-medium tabular-nums">{ai.mix[c]}</span>
                    <span className="w-9 text-right font-mono text-xs text-muted-foreground tabular-nums">{pct(ai.mix[c])}%</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="min-w-0 flex-1 text-sm text-muted-foreground">
                Tỉ lệ độ tin cậy Cao / Trung bình / Không chắc hiện khi có incident được AI chẩn đoán trong kỳ.
              </p>
            )}
          </div>
          {ai.diagnosed ? (
            <div className="mt-auto flex h-3.5 w-full gap-0.5 overflow-hidden rounded-full bg-muted" role="img" aria-label="Tỉ lệ độ tin cậy">
              {CONFIDENCE_ORDER.filter((c) => ai.mix[c] > 0).map((c) => (
                <span key={c} className={cn("h-full", BAR_CLASS[c])} style={{ width: `${(ai.mix[c] / ai.diagnosed) * 100}%` }} />
              ))}
            </div>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

// ---------- Việc của SRE (một card, hai tab) ----------

/** Số dòng mỗi tab; nhiều hơn thì "Xem tất cả". */
/** 4 dòng vừa chiều cao card (cao bằng Xu hướng sự cố bên phải); nhiều hơn thì hiện "còn N mục khác". */
const SRE_VISIBLE = 4;

function RowLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <li>
      {/* Card chỉ rộng 40% (hàng 2 Tổng quan): mỗi dòng hai tầng, tầng trên tiêu đề, tầng dưới thông tin phụ. */}
      <Link
        href={href}
        className="flex items-center gap-3 px-4 py-3 text-sm transition-colors outline-none hover:bg-muted/50 focus-visible:bg-muted/50"
      >
        {children}
      </Link>
    </li>
  );
}

/**
 * "Công việc cần xử lý" (SRE, card trái hàng 2 Tổng quan): hai tab kèm số lượng, đổi tab chỉ đổi danh sách bên dưới:
 * Cần phân loại (New / Diagnosing / Uncertain) và Đề xuất cần gửi duyệt (nháp / hết hạn, từ GET /incidents/{id}).
 * Mở mặc định tab đang có việc. Team Lead thấy ProposalApprovalsCard ở cùng vị trí (panels.tsx).
 */
export function SreWorkCard({
  triage,
  candidates,
  details,
  ready,
  now,
}: {
  triage: Incident[];
  candidates: Incident[];
  details: Record<string, IncidentDetail>;
  ready: boolean;
  now: number;
}) {
  const drafts = candidates.flatMap((inc) => submittableProposals(details[inc.id]).map((p) => ({ inc, p })));
  const [tab, setTab] = useState<"triage" | "drafts" | null>(null);
  const active = tab ?? (triage.length || !drafts.length ? "triage" : "drafts");

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b pt-4 pb-0">
        <div className="row-span-2 min-w-0 space-y-1">
          <CardTitle className="text-base font-semibold">Công việc cần xử lý</CardTitle>
          <CardDescription>Các nhiệm vụ đang chờ SRE thực hiện</CardDescription>
        </div>
        {/* "Xem tất cả" ở góc trên phải, ngang tiêu đề, giống Service bị ảnh hưởng / Hoạt động gần đây. */}
        <CardAction>
          <ViewAll href="/incidents" />
        </CardAction>
        <Tabs value={active} onValueChange={(v) => v && setTab(v as "triage" | "drafts")} className="col-span-full">
          <TabsList variant="line" className="h-10 gap-2">
            <TabsTrigger value="triage" className={TAB_ACTIVE_BLUE}>
              Cần phân loại <TabCount n={triage.length} />
            </TabsTrigger>
            <TabsTrigger value="drafts" className={TAB_ACTIVE_BLUE}>
              Đề xuất cần gửi duyệt <TabCount n={ready ? drafts.length : null} />
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </CardHeader>
      {/* flex-1: phần thân chiếm hết chiều cao còn lại của card để trạng thái rỗng nằm giữa. */}
      <CardContent className="flex flex-1 flex-col px-0">
        {active === "triage" ? (
          triage.length ? (
            <ul className="divide-y">
              {triage.slice(0, SRE_VISIBLE).map((inc) => (
                <RowLink key={inc.id} href={`/incidents/${encodeURIComponent(inc.id)}`}>
                  <SeverityBadge severity={inc.severity} tone="soft" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{incidentSummary(inc) ?? inc.id}</p>
                    <p className="flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
                      <span className="font-mono">{inc.id}</span>
                      <MetaItem icon={ClockIcon}>{relativeTime(inc.opened_at, now)}</MetaItem>
                    </p>
                  </div>
                  <StatusBadge status={inc.status} needsHuman={needsHumanAction(inc)} />
                  <ArrowRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                </RowLink>
              ))}
            </ul>
          ) : (
            <EmptyState icon={CircleCheckIcon} className="flex-1 py-8">
              Không có incident nào cần phân loại.
            </EmptyState>
          )
        ) : !ready && candidates.length ? (
          <p className="px-4 py-6 text-sm text-muted-foreground">Đang tải đề xuất…</p>
        ) : drafts.length ? (
          <ul className="divide-y">
            {drafts.slice(0, SRE_VISIBLE).map(({ inc, p }) => (
              <RowLink key={p.id} href={`/incidents/${encodeURIComponent(inc.id)}#proposal-${encodeURIComponent(p.id)}`}>
                <ProposalStatusBadge status={p.status} />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-mono font-medium" title={describeAction(p)}>
                    {describeAction(p)}
                  </p>
                  <p className="flex min-w-0 flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
                    <span className="font-mono">{inc.id}</span>
                    <span className="font-mono">{p.id}</span>
                    {incidentSummary(inc) ? <span className="truncate">{incidentSummary(inc)}</span> : null}
                  </p>
                </div>
                <span className="shrink-0 text-xs text-muted-foreground">Mở để gửi duyệt</span>
                <ArrowRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </RowLink>
            ))}
          </ul>
        ) : (
          <EmptyState icon={CircleCheckIcon} className="flex-1 py-8">
            Không có đề xuất nào cần gửi duyệt.
          </EmptyState>
        )}
      </CardContent>
      {(active === "triage" ? triage.length : drafts.length) > SRE_VISIBLE ? (
        <div className="border-t px-4 py-3 text-sm">
          <ViewAll href="/incidents" />
          <span className="ml-2 text-muted-foreground">
            còn {(active === "triage" ? triage.length : drafts.length) - SRE_VISIBLE} mục khác
          </span>
        </div>
      ) : null}
    </Card>
  );
}

/** Tab đang chọn: chữ, gạch chân và ô số màu xanh (primary) thay cho màu đen mặc định của Tabs "line". */
const TAB_ACTIVE_BLUE = "px-3 data-active:text-primary after:bg-primary dark:data-active:text-primary";

/** Ô số cạnh tên tab: căn giữa theo chiều dọc với chữ; tab đang chọn tô xanh nhạt. */
function TabCount({ n }: { n: number | null }) {
  return (
    <Badge
      variant="secondary"
      className="inline-flex h-5 min-w-5 items-center justify-center px-1.5 text-[11px] leading-none tabular-nums in-data-active:bg-primary/10 in-data-active:text-primary"
    >
      {n ?? "…"}
    </Badge>
  );
}
