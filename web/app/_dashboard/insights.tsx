"use client";

// Khối bổ sung của Tổng quan (benchmark: PagerDuty Analytics, Langfuse / LangSmith, SAP Fiori Overview Page):
// - AiQualityCard: vòng tỉ lệ AI không chắc + số lượng, tỉ lệ từng mức độ tin cậy.
// - SreWorkCard (SRE): "Công việc cần xử lý", hai tab Cần phân loại (New / Diagnosing / Uncertain) và Đề xuất cần gửi duyệt.
// Thiếu dữ liệu → "—" / trạng thái rỗng, không bao giờ tự hiện 0.
import { ArrowRightIcon, CircleCheckIcon, ClockIcon } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { ProposalStatusBadge, SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { CONFIDENCE_LABEL, describeAction, incidentSummary, needsHumanAction, relativeTime } from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem } from "@/components/update-status";
import type { Confidence, Incident, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { CardHeading, KPI_CARD } from "./kpi-row";
import { submittableProposals, type AiQuality } from "./metrics";

function ViewAll({ href }: { href: string }) {
  return (
    <Link href={href} className={cn(buttonVariants({ variant: "link", size: "sm" }), "h-auto gap-1 px-0")}>
      Xem tất cả
      <ArrowRightIcon className="size-3.5" aria-hidden />
    </Link>
  );
}

// ---------- Chất lượng chẩn đoán AI ----------

const CONFIDENCE_ORDER: Confidence[] = ["high", "medium", "uncertain"];
const DOT_CLASS: Record<Confidence, string> = { high: "bg-conf-high", medium: "bg-conf-medium", uncertain: "bg-conf-uncertain" };
const ARC_CLASS: Record<Confidence, string> = { high: "stroke-conf-high", medium: "stroke-conf-medium", uncertain: "stroke-conf-uncertain" };

/** Khe hở giữa hai cung liền nhau (tỉ lệ của cả vòng). */
const ARC_GAP = 0.012;

/**
 * Cung tròn từ tỉ lệ `start` tới `end` (0–1, tính từ đỉnh, theo chiều kim đồng hồ), tâm (50,50). Vẽ bằng path thật
 * thay cho stroke-dasharray (dasharray làm lệch mép, để lại vệt ở chỗ nối).
 */
function arcPath(start: number, end: number, r = 43): string {
  const at = (t: number) => `${50 + r * Math.sin(t * 2 * Math.PI)} ${50 - r * Math.cos(t * 2 * Math.PI)}`;
  return `M ${at(start)} A ${r} ${r} 0 ${end - start > 0.5 ? 1 : 0} 1 ${at(end)}`;
}

/**
 * Vòng tỉ lệ ba mức độ tin cậy (theo thứ tự danh sách, theo chiều kim đồng hồ từ đỉnh); giữa là % AI không chắc.
 * Chưa có chẩn đoán → vòng xám, "—".
 */
function Doughnut({ ai }: { ai: AiQuality }) {
  const text = ai.uncertainRate === null ? "—" : `${Math.round(ai.uncertainRate * 100)}%`;
  const share = (c: Confidence) => (ai.diagnosed ? ai.mix[c] / ai.diagnosed : 0);
  const arcs = CONFIDENCE_ORDER.map((c, i) => ({
    c,
    length: share(c),
    start: CONFIDENCE_ORDER.slice(0, i).reduce((sum, prev) => sum + share(prev), 0),
  })).filter((a) => a.length > 0);
  const label = ai.diagnosed
    ? `Độ tin cậy: ${CONFIDENCE_ORDER.map((c) => `${CONFIDENCE_LABEL[c]} ${Math.round(share(c) * 100)}%`).join(", ")}`
    : "Độ tin cậy: chưa có dữ liệu";
  return (
    <div className="relative size-34 shrink-0 @[21rem]:size-44 @[26rem]:size-48" role="img" aria-label={label}>
      <svg viewBox="0 0 100 100" className="size-full" aria-hidden>
        {/* Vòng nền chỉ khi trống; một nhóm chiếm 100% thì vẽ cả vòng (cung trùng đầu cuối không vẽ được). */}
        {arcs.length === 0 || arcs[0].length === 1 ? (
          <circle cx="50" cy="50" r="43" fill="none" strokeWidth="12" className={arcs[0] ? ARC_CLASS[arcs[0].c] : "stroke-border"} />
        ) : (
          arcs.map((a) => {
            // Cung nhỏ hơn khe hở (vd. 1 trên 100) thì thu khe lại, nếu không điểm cuối đứng trước điểm đầu và cung vẽ sai.
            const gap = Math.min(ARC_GAP, a.length / 2);
            return (
              <path key={a.c} d={arcPath(a.start + gap / 2, a.start + a.length - gap / 2)} fill="none" strokeWidth="12" className={ARC_CLASS[a.c]} />
            );
          })
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center" aria-hidden>
        <span className="text-[2rem]/none font-semibold tracking-tight text-kpi-text tabular-nums">{text}</span>
        <span className="text-sm text-muted-foreground">{CONFIDENCE_LABEL.uncertain}</span>
      </div>
    </div>
  );
}

export function AiQualityCard({ ai, rangePhrase }: { ai: AiQuality; rangePhrase: string }) {
  return (
    <Card className={cn(KPI_CARD, "gap-3")}>
      <div className="flex flex-col gap-(--title-gap)">
        <CardHeading
          title="Chất lượng chẩn đoán AI"
          hint="Mức độ tin cậy của AI khi chẩn đoán incident. Chỉ tính incident được tạo trong kỳ đã có kết luận; incident đang chẩn đoán chưa có kết luận nên số này có thể nhỏ hơn thẻ Tổng incident. Số ở giữa vòng tròn là tỷ lệ AI chưa chắc chắn."
        />
        <p className="text-sm text-muted-foreground">
          {ai.diagnosed} / {ai.opened} incident {rangePhrase} đã có kết luận
        </p>
      </div>
      {/* Cỡ vòng và khoảng cách co theo bề ngang card (container query) để chú thích không bị cắt chữ. */}
      <div className="@container flex flex-1">
        <div className="flex flex-1 flex-col items-center justify-center gap-5 sm:flex-row sm:gap-2.5 @[21rem]:sm:gap-4 @[26rem]:sm:gap-8">
          <Doughnut ai={ai} />
          <ul className="w-full min-w-0 flex-1 space-y-3">
            {CONFIDENCE_ORDER.map((c) => (
              <li key={c} className="flex items-center gap-1.5 text-[13px] leading-5">
                <span className={cn("size-2 shrink-0 rounded-full", DOT_CLASS[c])} aria-hidden />
                <span className="min-w-0 flex-1 truncate text-kpi-text">{CONFIDENCE_LABEL[c]}</span>
                <span className="w-5 text-right font-semibold text-kpi-text tabular-nums">{ai.mix[c]}</span>
                {/* Chưa có chẩn đoán thì bỏ hẳn cột tỉ lệ, số lượng nằm sát mép phải. */}
                {ai.diagnosed ? (
                  <span className="w-8 text-right text-muted-foreground tabular-nums">{Math.round((ai.mix[c] / ai.diagnosed) * 100)}%</span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  );
}

// ---------- Việc của SRE (một card, hai tab) ----------

/** Số dòng mỗi tab; nhiều hơn thì "Xem tất cả". */
/** 4 dòng vừa chiều cao card (cao bằng Xu hướng sự cố bên phải); nhiều hơn thì hiện "còn N mục khác". */
const SRE_VISIBLE = 4;

function RowLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <li className="@container">
      {/* Mỗi mục một hàng ngang, căn giữa theo chiều dọc (xem RowBody). */}
      <Link
        href={href}
        className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 text-sm @2xl:flex-nowrap transition-colors outline-none hover:bg-muted/50 focus-visible:bg-muted/50"
      >
        {children}
      </Link>
    </li>
  );
}

/**
 * "Công việc cần xử lý" (SRE, hàng 3 Tổng quan): hai tab kèm số lượng, đổi tab chỉ đổi danh sách bên dưới:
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
        <div className="row-span-2 flex min-w-0 flex-col gap-(--title-gap)">
          <CardTitle className="text-base font-semibold">Công việc cần xử lý</CardTitle>
          <CardDescription>Các nhiệm vụ đang chờ SRE thực hiện</CardDescription>
        </div>
        {/* "Xem tất cả" ở góc trên phải, ngang tiêu đề, giống Service bị ảnh hưởng / Hoạt động gần đây. */}
        <CardAction>
          <ViewAll href="/incidents" />
        </CardAction>
        <Tabs value={active} onValueChange={(v) => v && setTab(v as "triage" | "drafts")} className="col-span-full">
          <TabsList variant="line" className="h-10 gap-2">
            <TabsTrigger value="triage" className={TAB_ACTIVE}>
              Cần phân loại <TabCount n={triage.length} />
            </TabsTrigger>
            <TabsTrigger value="drafts" className={TAB_ACTIVE}>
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
                  <span className={BADGE_SLOT}>
                    <SeverityBadge severity={inc.severity} tone="soft" />
                  </span>
                  <RowBody title={incidentSummary(inc) ?? inc.id} id={inc.id} time={inc.opened_at} now={now} />
                  <StatusBadge status={inc.status} needsHuman={needsHumanAction(inc)} className="ml-auto @2xl:ml-0" />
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
                <span className={BADGE_SLOT}>
                  <ProposalStatusBadge status={p.status} />
                </span>
                <RowBody title={describeAction(p)} titleClassName="font-mono" id={inc.id} time={p.created_at} now={now}>
                  {/* Mã đề xuất và tóm tắt chỉ hiện khi card đủ rộng, để hàng không bị chật. */}
                  <span className="hidden min-w-0 truncate text-xs text-muted-foreground @5xl:block">
                    <span className="font-mono">{p.id}</span> {incidentSummary(inc)}
                  </span>
                </RowBody>
                <span className="ml-auto shrink-0 text-xs text-muted-foreground @2xl:ml-0">Mở để gửi duyệt</span>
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

/** Ô badge đầu dòng rộng cố định để tên, mã Incident và thời gian bắt đầu cùng một cột ở mọi dòng, cả hai tab. */
const BADGE_SLOT = "flex w-28 shrink-0";

/**
 * Một hàng: tên → mã Incident → đồng hồ + thời gian. Card hẹp (dưới 42rem, vd. điện thoại) không đủ chỗ nên
 * phần này xuống hàng riêng dưới hai badge, tên một dòng, mã và thời gian dòng kế.
 */
function RowBody({
  title,
  titleClassName,
  id,
  time,
  now,
  children,
}: {
  title: string;
  titleClassName?: string;
  id: string;
  time: string;
  now: number;
  children?: ReactNode;
}) {
  return (
    <div className="order-last flex min-w-0 basis-full flex-wrap items-center gap-x-3 @2xl:order-none @2xl:flex-1 @2xl:basis-0 @2xl:flex-nowrap">
      <p className={cn("min-w-0 basis-full truncate font-medium @2xl:basis-auto", titleClassName)} title={title}>
        {title}
      </p>
      <span className="shrink-0 font-mono text-xs text-muted-foreground">{id}</span>
      <span className="shrink-0 text-xs text-muted-foreground">
        <MetaItem icon={ClockIcon}>{relativeTime(time, now)}</MetaItem>
      </span>
      {children}
    </div>
  );
}

/** Tab đang chọn của Tabs "line": chữ và gạch chân màu chữ chính, ô số nền --active. */
const TAB_ACTIVE = "px-3";

/** Ô số cạnh tên tab: căn giữa theo chiều dọc với chữ; tab đang chọn tô xanh nhạt. */
function TabCount({ n }: { n: number | null }) {
  return (
    <Badge
      variant="secondary"
      className="inline-flex h-5 min-w-5 items-center justify-center px-1.5 text-xs leading-none tabular-nums in-data-active:bg-active in-data-active:text-active-foreground"
    >
      {n ?? "…"}
    </Badge>
  );
}
