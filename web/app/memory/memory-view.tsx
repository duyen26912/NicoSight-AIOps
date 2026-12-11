"use client";

// Trang Memory / Kho tri thức (G4-15, F9 / PRD v2.5): người vận hành thấy agent đang nhớ gì và gỡ lý do sai.
// Tab đang mở giữ trên URL (?tab=) để gửi link. SRE và Team Lead đều xem; chỉ Team Lead thu hồi lý do từ chối.
import {
  ArchiveXIcon,
  BookOpenIcon,
  ClockIcon,
  DatabaseIcon,
  FileTextIcon,
  FlaskConicalIcon,
  RefreshCwIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { computeKpis as computeIncidentKpis } from "@/app/incidents/kpi";
import { useIncidents } from "@/app/incidents/use-incidents";
import { FAULT_TYPE_LABEL, formatDateTime } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { PageTourButton } from "@/components/page-tour-button";
import { usePageTour } from "@/components/product-tour";
import { RunbookViewer } from "@/components/runbook-viewer";
import { StatCard } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem, MetaLine } from "@/components/update-status";
import { useAuth } from "@/lib/auth";
import { MEMORY_VI } from "@/lib/i18n";
import type { FaultType, KnowledgeSummary, SourceStats } from "@/lib/types";
import { cn } from "@/lib/utils";

import { datasetLabel, memoryTab, SOURCE_LABEL, SOURCE_ORDER, trainMatrix, type MemoryTab } from "./display";
import { PostMortemsTab } from "./postmortems-tab";
import { RejectionsTab } from "./rejections-tab";
import { RunbooksTab } from "./runbooks-tab";
import { useKnowledge } from "./use-knowledge";

/** "2 bộ dữ liệu, 6 loại lỗi" (train_breakdown); chưa có số liệu thì mô tả chung. */
function trainFootnote(summary: KnowledgeSummary | undefined): string {
  const m = trainMatrix(summary?.train_breakdown ?? []);
  return m.total ? `${m.datasets.length} bộ dữ liệu, ${m.faults.length} loại lỗi` : "Thẻ sự cố mẫu từ tập Train";
}

function stat(summary: KnowledgeSummary | undefined, source: SourceStats["source"]): SourceStats | undefined {
  return summary?.sources.find((s) => s.source === source);
}

/** Cỡ số giữ như trang Nhật ký audit; chỉ thu lại khi cả hàng 5 thẻ bị hẹp. */
const STAT_VALUE = "@max-[66rem]/stats:text-2xl";

export function MemoryView() {
  const { user } = useAuth();
  const isLead = user?.role === "lead";
  const { data, postmortems, postmortemsError, error, loading, fetching, updatedAt, refresh, replaceRejection } = useKnowledge();
  const [runbook, setRunbook] = useState<string | null>(null);

  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = memoryTab(params.get("tab"));
  const setTab = (t: MemoryTab) => {
    const next = new URLSearchParams(params);
    if (t === "postmortems") next.delete("tab");
    else next.set("tab", t);
    const qs = next.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  };

  const summary = data?.summary;
  const total = summary?.sources.reduce((n, s) => n + s.count, 0) ?? 0;
  const withVector = summary?.sources.reduce((n, s) => n + s.with_vector, 0) ?? 0;
  const runbookStat = stat(summary, "runbook");
  const trainStat = stat(summary, "train_incident");
  const busy = loading && !data;
  usePageTour("memory", data !== null);

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Kho tri thức"
        description={
          <>
            <span className="block">Kho tri thức agent tra cứu khi chẩn đoán: post-mortem, đề xuất bị từ chối, runbook và sự cố Train</span>
            <MetaLine className="mt-1">
              <MetaItem icon={ClockIcon}>Lần nạp runbook / sự cố Train gần nhất {formatDateTime(summary?.last_ingest_at)}</MetaItem>
              {updatedAt ? <MetaItem icon={RefreshCwIcon}>Tải lúc {formatDateTime(updatedAt.toISOString())}</MetaItem> : null}
            </MetaLine>
          </>
        }
        actions={
          <>
            <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={fetching}>
              <RefreshCwIcon aria-hidden className={fetching ? "animate-spin" : undefined} />
              Làm mới
            </Button>
            <PageTourButton tour="memory" />
          </>
        }
      />

      {error ? (
        <ErrorBanner error={error} what="kho tri thức" staleSince={updatedAt} hasData={data !== null} onRetry={refresh} retrying={fetching} />
      ) : null}

      <div className="@container/stats">
        <section aria-label="Tổng quan kho tri thức" data-tour="memory-stats" className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5 min-[1400px]:gap-4">
          <StatCard
            label="Có vector"
            icon={DatabaseIcon}
            tone="info"
            loading={busy}
            value={
              summary ? (
                <>
                  {withVector}
                  <span className="text-base font-medium text-muted-foreground">/{total}</span>
                </>
              ) : (
                "—"
              )
            }
            valueClassName={STAT_VALUE}
            note="Tra được theo ngữ nghĩa"
            hint="Số bản ghi đã tạo vector (embedding) trên tổng số mục runbook, sự cố Train và lý do từ chối (không gồm post-mortem). Nhờ vector, agent tìm được nội dung gần nghĩa dù khác từ."
          />
          <StatCard
            label={MEMORY_VI.postmortems}
            icon={FileTextIcon}
            valueClassName={STAT_VALUE}
            tone="success"
            loading={busy}
            value={summary ? summary.postmortems_saved : "—"}
            note={summary ? `${summary.postmortems_in_memory} bản agent đang dùng` : "Số bản đã lưu"}
            hint="Post-mortem là bản tổng kết sau sự cố: nguyên nhân gốc, cách xử lý và bài học. Số lớn là bản SRE đã lưu; chỉ bản được Team Lead đóng mới thành bộ nhớ agent dùng khi chẩn đoán. Incident chưa viết post-mortem không tính ở đây, xem thẻ Cần post-mortem ở trang Incident."
            pressed={tab === "postmortems"}
            onClick={() => setTab("postmortems")}
          />
          <StatCard
            label={MEMORY_VI.rejections}
            icon={ArchiveXIcon}
            valueClassName={STAT_VALUE}
            tone="critical"
            loading={busy}
            value={summary ? summary.rejections_active : "—"}
            note={summary ? `Còn hiệu lực, ${summary.rejections_retracted} đã thu hồi` : "Còn hiệu lực"}
            hint="Đề xuất xử lý đã bị người duyệt từ chối kèm lý do, được agent tra cứu khi chẩn đoán. Team Lead có thể thu hồi lý do sai."
            pressed={tab === "rejections"}
            onClick={() => setTab("rejections")}
          />
          <StatCard
            label="Runbook"
            icon={BookOpenIcon}
            valueClassName={STAT_VALUE}
            tone="high"
            loading={busy}
            value={summary ? summary.runbook_documents : "—"}
            note={runbookStat ? `${runbookStat.count} mục tra cứu` : "Số tài liệu"}
            hint="Runbook là tài liệu hướng dẫn từng bước để xử lý một loại sự cố."
            pressed={tab === "runbooks"}
            onClick={() => setTab("runbooks")}
          />
          <StatCard
            label="Sự cố Train"
            icon={FlaskConicalIcon}
            valueClassName={STAT_VALUE}
            tone="violet"
            loading={busy}
            value={trainStat ? trainStat.count : "—"}
            note={trainFootnote(summary)}
            hint="Thẻ sự cố mẫu dựng từ tập Train, giúp agent so khớp sự cố mới với sự cố đã biết."
            pressed={tab === "train"}
            onClick={() => setTab("train")}
          />
        </section>
      </div>

      <Tabs value={tab} onValueChange={(v) => v && setTab(memoryTab(v))} className="gap-4">
        <TabsList data-tour="memory-tabs" className="max-w-full flex-wrap justify-start group-data-horizontal/tabs:h-auto [&>[data-slot=tabs-trigger]]:h-8">
          <TabsTrigger value="postmortems" className="px-3">
            <FileTextIcon aria-hidden />
            {MEMORY_VI.postmortems}
          </TabsTrigger>
          <TabsTrigger value="rejections" className="px-3">
            <ArchiveXIcon aria-hidden />
            {MEMORY_VI.rejections}
          </TabsTrigger>
          <TabsTrigger value="runbooks" className="px-3">
            <BookOpenIcon aria-hidden />
            Runbook
          </TabsTrigger>
          <TabsTrigger value="train" className="px-3">
            <FlaskConicalIcon aria-hidden />
            Sự cố Train
          </TabsTrigger>
        </TabsList>

        {/* Bọc các tab để tour làm nổi nội dung tab đang mở. */}
        <div data-tour="memory-content">
          <TabsContent value="postmortems" className="space-y-4">
            {postmortemsError ? (
              <ErrorBanner error={postmortemsError} what="post-mortem" staleSince={null} hasData={postmortems !== null} onRetry={refresh} retrying={fetching} />
            ) : null}
            <PostmortemDueNote />
            <PostMortemsTab items={postmortems} loading={loading} />
          </TabsContent>
          <TabsContent value="rejections">
            <RejectionsTab
              items={data?.rejections ?? []}
              loading={loading}
              loaded={data !== null}
              isLead={isLead}
              onRetracted={replaceRejection}
              onReload={refresh}
            />
          </TabsContent>
          <TabsContent value="runbooks">
            <RunbooksTab runbooks={data?.runbooks ?? []} loading={loading} loaded={data !== null} onOpen={setRunbook} />
          </TabsContent>
          <TabsContent value="train">
            <SourcesCard summary={summary} loading={loading} />
          </TabsContent>
        </div>
      </Tabs>

      <RunbookViewer target={runbook} onClose={() => setRunbook(null)} onNavigate={setRunbook} />
    </main>
  );
}

/**
 * Tab "Sự cố Train": chỉ đọc, để minh bạch kho có gì. Bảng chéo số thẻ theo bộ dữ liệu × loại lỗi
 * (`train_breakdown` của GET /knowledge/summary, G4-14), rồi bảng tổng theo nguồn của cả kho.
 */
function SourcesCard({ summary, loading }: { summary: KnowledgeSummary | undefined; loading: boolean }) {
  const matrix = trainMatrix(summary?.train_breakdown ?? []);
  return (
    <div className="space-y-4">
      <Card className="gap-0 py-0">
        <CardHeader className="border-b py-4 md:px-6">
          <CardTitle className="flex items-baseline gap-2 text-lg font-semibold">
            Sự cố Train theo bộ dữ liệu và loại lỗi
            {summary ? <span className="text-sm font-normal text-muted-foreground tabular-nums">{matrix.total} thẻ</span> : null}
          </CardTitle>
          <CardDescription>
            Thẻ sự cố mẫu dựng từ tập Train (scripts/build_train_cards.py) giúp agent so khớp sự cố mới với sự cố đã biết. Chỉ đọc.
          </CardDescription>
        </CardHeader>
        {matrix.total ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-muted/60">
                <tr className="[&_th]:h-11 [&_th]:px-4 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:whitespace-nowrap [&_th]:text-muted-foreground [&_th]:uppercase">
                  <th className="md:pl-6">Bộ dữ liệu</th>
                  {matrix.faults.map((f) => (
                    <th key={f} className="text-right" title={FAULT_TYPE_LABEL[f as FaultType] ?? f}>
                      {f}
                    </th>
                  ))}
                  <th className="text-right">Tổng</th>
                  <th className="text-right md:pr-6">Có vector</th>
                </tr>
              </thead>
              <tbody>
                {matrix.datasets.map((d) => (
                  <tr key={d} className="border-t [&_td]:px-4 [&_td]:py-3">
                    <td className="font-medium whitespace-nowrap md:pl-6">{datasetLabel(d)}</td>
                    {matrix.faults.map((f) => (
                      <td key={f} className={cn("text-right tabular-nums", !matrix.count[d][f] && "text-muted-foreground")}>
                        {matrix.count[d][f] || "—"}
                      </td>
                    ))}
                    <td className="text-right font-semibold tabular-nums">{matrix.rowTotal[d]}</td>
                    <td className="text-right tabular-nums md:pr-6">
                      {matrix.rowVector[d]}/{matrix.rowTotal[d]}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t bg-muted/30">
                <tr className="[&_td]:px-4 [&_td]:py-3">
                  <td className="font-semibold md:pl-6">Tổng</td>
                  {matrix.faults.map((f) => (
                    <td key={f} className="text-right font-semibold tabular-nums">
                      {matrix.colTotal[f]}
                    </td>
                  ))}
                  <td className="text-right font-semibold tabular-nums">{matrix.total}</td>
                  <td className="text-right tabular-nums md:pr-6">
                    {matrix.withVector}/{matrix.total}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        ) : (
          <EmptyState icon={FlaskConicalIcon}>
            {summary
              ? "Kho chưa có thẻ sự cố Train nào, chạy ingest để nạp."
              : loading
                ? "Đang tải kho tri thức…"
                : "Chưa tải được dữ liệu, xem thông báo lỗi phía trên."}
          </EmptyState>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base font-semibold">Các nguồn trong kho</CardTitle>
          <CardDescription>Số bản ghi agent tra cứu được theo từng nguồn</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-left text-sm">
              <thead className="bg-muted/60">
                <tr className="[&_th]:h-11 [&_th]:px-4 [&_th]:text-xs [&_th]:font-semibold [&_th]:tracking-wide [&_th]:text-muted-foreground [&_th]:uppercase">
                  <th>Nguồn</th>
                  <th className="text-right">Số bản ghi</th>
                  <th className="text-right">Có vector</th>
                  <th>Cập nhật gần nhất</th>
                </tr>
              </thead>
              <tbody>
                {SOURCE_ORDER.map((source) => {
                  const s = stat(summary, source);
                  return (
                    <tr key={source} className="border-t [&_td]:px-4 [&_td]:py-3">
                      <td className="font-medium">
                        <span className="inline-flex items-center gap-2">
                          <DatabaseIcon className="size-4 text-muted-foreground" aria-hidden />
                          {SOURCE_LABEL[source]}
                        </span>
                      </td>
                      <td className="text-right tabular-nums">{s ? s.count : "—"}</td>
                      <td className="text-right tabular-nums">{s ? s.with_vector : "—"}</td>
                      <td className="tabular-nums">{formatDateTime(s?.last_updated_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-muted-foreground">Model tạo embedding</dt>
              <dd className="mt-1 font-mono">{summary?.embedding_models.length ? summary.embedding_models.join(", ") : "—"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Lần nạp runbook / sự cố Train gần nhất</dt>
              <dd className="mt-1 tabular-nums">{formatDateTime(summary?.last_ingest_at)}</dd>
            </div>
          </dl>
        </CardContent>
      </Card>
    </div>
  );
}

/**
 * G7-04: trang Incident đếm incident CẦN viết post-mortem, còn Kho tri thức đếm bản ĐÃ lưu; không nói rõ thì người xem
 * tưởng hai số lệch nhau. Dòng này nói rõ và dẫn sang danh sách incident đã lọc sẵn (cùng định nghĩa với thẻ ở đó).
 */
function PostmortemDueNote() {
  const { data } = useIncidents();
  const k = data ? computeIncidentKpis(data) : null;
  const pending = k ? k.postmortemDue - k.changesRequested : 0;
  return (
    <p className="text-sm text-muted-foreground">
      Kho chỉ chứa post-mortem SRE đã lưu; bản được Team Lead đóng mới thành bộ nhớ agent dùng khi chẩn đoán.
      {pending ? (
        <>
          {" "}
          <Link href="/incidents?review=pending" className="text-link underline">
            {pending} incident đang cần post-mortem
          </Link>
        </>
      ) : null}
      {k?.changesRequested ? (
        <>
          {pending ? ", " : " "}
          <Link href="/incidents?review=changes_requested" className="text-link underline">
            {k.changesRequested} bản bị trả lại cần sửa
          </Link>
        </>
      ) : null}
      {pending || k?.changesRequested ? " (chưa vào kho)." : null}
    </p>
  );
}
