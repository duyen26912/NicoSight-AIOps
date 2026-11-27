"use client";

// Trang Memory / Kho tri thức (G4-15, F9 / PRD v2.5): người vận hành thấy agent đang nhớ gì và gỡ lý do sai.
// Thẻ tổng quan (số bản ghi theo nguồn, số có vector, lần ingest gần nhất) + 3 tab: Lý do bị từ chối · Runbook ·
// Sự cố Train. Tab đang mở giữ trên URL (?tab=) để gửi link. SRE và Team Lead đều xem; chỉ Team Lead thu hồi.
import {
  ArchiveXIcon,
  BookOpenIcon,
  BrainIcon,
  ClockIcon,
  DatabaseIcon,
  FlaskConicalIcon,
  RefreshCwIcon,
  SparklesIcon,
} from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { formatDateTime } from "@/components/incident-display";
import { PageHeader } from "@/components/page-header";
import { RunbookViewer } from "@/components/runbook-viewer";
import { StatCard } from "@/components/stat-card";
import { ErrorBanner } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MetaItem, MetaLine } from "@/components/update-status";
import { useAuth } from "@/lib/auth";
import type { KnowledgeSummary, SourceStats } from "@/lib/types";

import { SOURCE_LABEL, SOURCE_ORDER } from "./display";
import { RejectionsTab } from "./rejections-tab";
import { RunbooksTab } from "./runbooks-tab";
import { useKnowledge } from "./use-knowledge";

const TABS = ["rejections", "runbooks", "train"] as const;
type TabKey = (typeof TABS)[number];

function stat(summary: KnowledgeSummary | undefined, source: SourceStats["source"]): SourceStats | undefined {
  return summary?.sources.find((s) => s.source === source);
}

export function MemoryView() {
  const { user } = useAuth();
  const isLead = user?.role === "lead";
  const { data, error, loading, fetching, updatedAt, refresh, replaceRejection } = useKnowledge();
  const [runbook, setRunbook] = useState<string | null>(null);

  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const raw = params.get("tab");
  const tab: TabKey = TABS.includes(raw as TabKey) ? (raw as TabKey) : "rejections";
  const setTab = (t: TabKey) => {
    const next = new URLSearchParams(params);
    if (t === "rejections") next.delete("tab");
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

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="Kho tri thức (Memory)"
        description={
          <>
            <span className="block">Kho tri thức agent tra cứu khi chẩn đoán: lý do bị từ chối, runbook, sự cố Train</span>
            <MetaLine className="mt-1">
              <MetaItem icon={ClockIcon}>Lần ingest gần nhất {formatDateTime(summary?.last_ingest_at)}</MetaItem>
              {updatedAt ? <MetaItem icon={RefreshCwIcon}>Tải lúc {formatDateTime(updatedAt.toISOString())}</MetaItem> : null}
            </MetaLine>
          </>
        }
        actions={
          <Button variant="outline" size="lg" className="bg-card" onClick={refresh} disabled={fetching}>
            <RefreshCwIcon aria-hidden className={fetching ? "animate-spin" : undefined} />
            Làm mới
          </Button>
        }
      />

      {error ? (
        <ErrorBanner error={error} what="kho tri thức" staleSince={updatedAt} hasData={data !== null} onRetry={refresh} retrying={fetching} />
      ) : null}

      <section aria-label="Tổng quan kho tri thức" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Lý do bị từ chối"
          icon={BrainIcon}
          tone="warning"
          loading={busy}
          value={summary ? summary.rejections_active : "—"}
          footnote={summary ? `Còn hiệu lực, ${summary.rejections_retracted} đã thu hồi` : "Còn hiệu lực"}
          pressed={tab === "rejections"}
          onClick={() => setTab("rejections")}
        />
        <StatCard
          label="Runbook"
          icon={BookOpenIcon}
          tone="info"
          loading={busy}
          value={summary ? summary.runbook_documents : "—"}
          footnote={runbookStat ? `${runbookStat.count} mục tra cứu` : "Số tài liệu"}
          pressed={tab === "runbooks"}
          onClick={() => setTab("runbooks")}
        />
        <StatCard
          label="Sự cố Train"
          icon={FlaskConicalIcon}
          tone="progress"
          loading={busy}
          value={trainStat ? trainStat.count : "—"}
          footnote="Thẻ sự cố mẫu từ tập Train"
          pressed={tab === "train"}
          onClick={() => setTab("train")}
        />
        <StatCard
          label="Có vector"
          icon={SparklesIcon}
          tone="success"
          loading={busy}
          value={summary ? `${withVector}/${total}` : "—"}
          footnote="Bản ghi tra được theo ngữ nghĩa"
        />
      </section>

      <Tabs value={tab} onValueChange={(v) => v && setTab(v as TabKey)} className="gap-4">
        <TabsList>
          <TabsTrigger value="rejections" className="px-3">
            <ArchiveXIcon aria-hidden />
            Lý do bị từ chối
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
          <SourcesCard summary={summary} />
        </TabsContent>
      </Tabs>

      <RunbookViewer target={runbook} onClose={() => setRunbook(null)} onNavigate={setRunbook} />
    </main>
  );
}

/**
 * Tab "Sự cố Train": chỉ đọc, để minh bạch kho có gì. Backend G4-14 hiện chỉ trả tổng theo nguồn
 * (GET /knowledge/summary), chưa có thống kê theo bộ / loại lỗi → hiện bảng theo nguồn và ghi chú điều đó.
 */
function SourcesCard({ summary }: { summary: KnowledgeSummary | undefined }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-medium">Sự cố Train và các nguồn trong kho</CardTitle>
        <CardDescription>
          Thẻ sự cố mẫu dựng từ tập Train (scripts/build_train_cards.py) giúp agent so khớp sự cố mới với sự cố đã biết. Chỉ đọc.
        </CardDescription>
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
            <dt className="text-xs text-muted-foreground">Lần ingest gần nhất</dt>
            <dd className="mt-1 tabular-nums">{formatDateTime(summary?.last_ingest_at)}</dd>
          </div>
        </dl>
        <p className="text-xs text-muted-foreground">
          Thống kê số thẻ theo bộ dữ liệu và loại lỗi sẽ hiện ở đây khi backend trả thêm số liệu này.
        </p>
      </CardContent>
    </Card>
  );
}
