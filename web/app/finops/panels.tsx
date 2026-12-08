"use client";

// Các khối dưới biểu đồ của trang FinOps: tách theo nhóm, phân vị, top incident, chat theo người hỏi.
import { MessageSquareIcon, TriangleAlertIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

import { formatDateTime } from "@/components/incident-display";
import { EmptyTableRow } from "@/components/states/empty-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Distribution, FinOpsSummary, IncidentCost, UsageGroup, UserChatCost } from "@/lib/types";

import { byCostDesc, formatCount, formatMs, formatPercent, formatUsd, share, totalTokens } from "./display";

const HEAD =
  "[&_th:first-child]:pl-4 md:[&_th:first-child]:pl-6 [&_th:last-child]:pr-4 md:[&_th:last-child]:pr-6";
const BODY = "[&_td:first-child]:pl-4 md:[&_td:first-child]:pl-6 [&_td:last-child]:pr-4 md:[&_td:last-child]:pr-6";
const NUM = "text-right tabular-nums";

function TableCard({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <Card className="min-w-0 gap-0 py-0">
      <CardHeader className="border-b py-4 md:px-6">
        <CardTitle className="text-base font-semibold">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {children}
    </Card>
  );
}

export function BreakdownCard({
  title,
  groups,
  total,
  labelOf,
}: {
  title: string;
  groups: UsageGroup[];
  total: number;
  labelOf: (key: string) => string;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-4">
          {byCostDesc(groups).map((g) => (
            <li key={g.key} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="min-w-0 truncate font-medium" title={g.key}>
                  {labelOf(g.key)}
                </span>
                <span className="shrink-0 tabular-nums">{formatUsd(g.cost_usd)}</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
                <div className="h-full rounded-full bg-primary" style={{ width: `${share(g.cost_usd, total) * 100}%` }} />
              </div>
              <div className="flex flex-wrap justify-between gap-x-3 text-xs text-muted-foreground tabular-nums">
                <span>{formatPercent(share(g.cost_usd, total))} tổng chi</span>
                <span>
                  {formatCount(g.calls)} lượt gọi, {formatCount(totalTokens(g))} token
                </span>
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

export function DistributionCard({ data }: { data: FinOpsSummary }) {
  const rows: { label: string; unit: string; d: Distribution; format: (v: number) => string }[] = [
    { label: "Chi phí mỗi incident", unit: "incident", d: data.per_incident_usd, format: formatUsd },
    { label: "Chi phí mỗi câu chat", unit: "câu hỏi", d: data.per_chat_question_usd, format: formatUsd },
    { label: "Độ trễ gọi LLM", unit: "lượt gọi", d: data.llm_latency_ms, format: formatMs },
  ];
  return (
    <TableCard title="Phân vị chi phí và độ trễ" description="p50 là mức giữa, 90% trường hợp không vượt p90">
      <Table>
        <TableHeader className={HEAD}>
          <TableRow className="hover:bg-transparent">
            <TableHead>Chỉ số</TableHead>
            <TableHead className="text-right">Số mẫu</TableHead>
            <TableHead className="text-right">p50</TableHead>
            <TableHead className="text-right">p90</TableHead>
            <TableHead className="text-right">Cao nhất</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className={BODY}>
          {rows.map((r) => (
            <TableRow key={r.label}>
              <TableCell className="font-medium">{r.label}</TableCell>
              <TableCell className={NUM}>
                {formatCount(r.d.count)} {r.unit}
              </TableCell>
              <TableCell className={NUM}>{r.d.count ? r.format(r.d.p50) : "—"}</TableCell>
              <TableCell className={NUM}>{r.d.count ? r.format(r.d.p90) : "—"}</TableCell>
              <TableCell className={NUM}>{r.d.count ? r.format(r.d.max) : "—"}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableCard>
  );
}

export function TopIncidentsCard({ items }: { items: IncidentCost[] }) {
  const router = useRouter();
  return (
    <TableCard title="Incident tốn chi phí nhất" description="Chi phí chẩn đoán RCA, tối đa 10 incident">
      <Table>
        <TableHeader className={HEAD}>
          <TableRow className="hover:bg-transparent">
            <TableHead>Incident</TableHead>
            <TableHead className="text-right">Chi phí</TableHead>
            <TableHead className="text-right">Lượt gọi</TableHead>
            <TableHead className="text-right">Lần chẩn đoán</TableHead>
            <TableHead className="text-right">Gần nhất</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className={BODY}>
          {items.length === 0 ? (
            <EmptyTableRow colSpan={5} icon={TriangleAlertIcon}>
              Chưa có lượt chẩn đoán nào trong khoảng này.
            </EmptyTableRow>
          ) : (
            items.map((i) => (
              // Bấm cả hàng để mở incident (như bảng ở trang Incident); mã vẫn là liên kết để dùng bàn phím / mở tab mới.
              <TableRow key={i.incident_id} className="cursor-pointer" onClick={() => router.push(`/incidents/${encodeURIComponent(i.incident_id)}`)}>
                <TableCell>
                  <Link
                    href={`/incidents/${encodeURIComponent(i.incident_id)}`}
                    onClick={(e) => e.stopPropagation()}
                    className="font-mono text-sm font-medium text-foreground no-underline hover:underline"
                  >
                    {i.incident_id}
                  </Link>
                </TableCell>
                <TableCell className={NUM}>{formatUsd(i.cost_usd)}</TableCell>
                <TableCell className={NUM}>{formatCount(i.calls)}</TableCell>
                <TableCell className={NUM}>{formatCount(i.runs)}</TableCell>
                <TableCell className={NUM}>{formatDateTime(i.last_at)}</TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </TableCard>
  );
}

export function ChatByUserCard({ items }: { items: UserChatCost[] }) {
  return (
    <TableCard title="Chi phí chat theo người hỏi" description="Trợ lý AI, xếp từ chi phí cao tới thấp">
      <Table>
        <TableHeader className={HEAD}>
          <TableRow className="hover:bg-transparent">
            <TableHead>Người hỏi</TableHead>
            <TableHead className="text-right">Chi phí</TableHead>
            <TableHead className="text-right">Câu hỏi</TableHead>
            <TableHead className="text-right">Lượt gọi</TableHead>
            <TableHead className="text-right">TB mỗi câu</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className={BODY}>
          {items.length === 0 ? (
            <EmptyTableRow colSpan={5} icon={MessageSquareIcon}>
              Chưa có câu chat nào trong khoảng này.
            </EmptyTableRow>
          ) : (
            [...items]
              .sort((a, b) => b.cost_usd - a.cost_usd)
              .map((u) => (
                <TableRow key={u.username}>
                  <TableCell className="font-mono text-sm">{u.username}</TableCell>
                  <TableCell className={NUM}>{formatUsd(u.cost_usd)}</TableCell>
                  <TableCell className={NUM}>{formatCount(u.questions)}</TableCell>
                  <TableCell className={NUM}>{formatCount(u.calls)}</TableCell>
                  <TableCell className={NUM}>{u.questions ? formatUsd(u.cost_usd / u.questions) : "—"}</TableCell>
                </TableRow>
              ))
          )}
        </TableBody>
      </Table>
    </TableCard>
  );
}
