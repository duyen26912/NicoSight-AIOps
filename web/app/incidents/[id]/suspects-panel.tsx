// Tab "Top-5 & đã loại" (G5-22): 5 nghi phạm của tầng thống kê kèm KẾT LUẬN CỦA AGENT cho từng service (nguyên nhân
// gốc / đã loại + lý do / agent không nêu), và các service bị loại ngoài top-5. Điểm thống kê đo mức bất thường, không
// phải xác suất là nguyên nhân: service chịu lỗi lan truyền thường bất thường mạnh hơn nguồn lỗi.
// G6-17: cột thứ tự cuối của agent (`rca.ranking`) cạnh hạng thống kê, badge thay đổi (`rca.changes`) theo service,
// banner khi agent kết luận ngoài top-5 hoặc nghiêng về một service mà bị bác; id bằng chứng là chip bấm được.
import {
  ArrowDownIcon,
  ArrowUpIcon,
  CircleHelpIcon,
  CircleSlashIcon,
  CrosshairIcon,
  ExternalLinkIcon,
  HistoryIcon,
  InfoIcon,
  ListOrderedIcon,
  TriangleAlertIcon,
} from "lucide-react";

import { DateTime } from "@/components/date-time";
import { EmptyState } from "@/components/states/empty-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ChangeNote, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { EvidenceRef, EvidenceRefs, EvidenceText } from "./evidence-ref";
import { agentRankFor, CHANGE_RELATION_LABEL, changesByService, rootOutsideTop5, uncertainLean, type AgentRank } from "./evidence-refs";
import { verdictFor } from "./overview";
import { suspectScores, tidyNumber } from "./readable";

/** Hạng agent + mũi tên so với hạng thống kê (agent đẩy lên / hạ xuống). */
function AgentRankCell({ r }: { r: AgentRank }) {
  if (r.rank === null) return <span className="text-muted-foreground" title="Agent không xếp service này">—</span>;
  const up = (r.shift ?? 0) > 0;
  const down = (r.shift ?? 0) < 0;
  return (
    <span
      className="inline-flex items-center gap-1"
      title={up ? `Agent đẩy lên ${r.shift} bậc so với thống kê` : down ? `Agent hạ xuống ${-r.shift!} bậc so với thống kê` : "Giữ nguyên hạng thống kê"}
    >
      {r.rank}
      {up ? <ArrowUpIcon className="size-3.5 text-primary" aria-label="lên" /> : null}
      {down ? <ArrowDownIcon className="size-3.5 text-muted-foreground" aria-label="xuống" /> : null}
    </span>
  );
}

const RELATION_CLASS: Record<ChangeNote["relation"], string> = {
  root_cause: "border-critical/40 bg-critical/10 text-critical",
  propagation_path: "border-warning/40 bg-warning/10 text-warning",
  suspect: "border-warning/40 bg-warning/10 text-warning",
  not_involved: "border-border bg-muted text-muted-foreground",
  remediation: "border-info/30 bg-info/10 text-info",
};

/** Thay đổi trong cửa sổ chẩn đoán của một service (sổ change_events, code phân loại quan hệ với kết luận). */
function ChangeBadges({ changes }: { changes: ChangeNote[] }) {
  return (
    <ul className="mt-1.5 flex flex-wrap gap-1">
      {changes.map((c) => (
        <li
          key={c.evidence_id}
          title={c.text}
          className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs", RELATION_CLASS[c.relation])}
        >
          <HistoryIcon className="size-3" aria-hidden />
          {CHANGE_RELATION_LABEL[c.relation]}
          {c.cited ? <span className="font-medium">· agent trích</span> : null}
          <EvidenceRef id={c.evidence_id} />
        </li>
      ))}
    </ul>
  );
}

export function SuspectsPanel({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  if (!rca) return <EmptyState icon={ListOrderedIcon}>Chưa có kết quả chẩn đoán.</EmptyState>;
  const rows = [...rca.top5].sort((a, b) => a.rank - b.rank);
  const inTop = new Set(rows.map((s) => s.service));
  const outside = rca.ruled_out.filter((r) => !inTop.has(r.service));
  const max = Math.max(...rows.map((s) => s.score), 0) || 1;
  const outsideRoot = rootOutsideTop5(rca);
  const lean = uncertainLean(rca);
  const changes = changesByService(rca);
  const hasRanking = rca.ranking.length > 0;
  const scores = suspectScores(rows);
  return (
    <div className="space-y-4 p-4">
      {outsideRoot ? (
        <div className="flex gap-2 rounded-lg border border-warning/40 bg-warning/5 p-3 text-sm">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <span>
            Agent kết luận <span className="font-mono font-semibold">{outsideRoot}</span>, <span className="font-semibold">ngoài top-5 thống kê</span>.
            Tầng thống kê không thấy service này bất thường nhất; kiểm bằng chứng của kết luận:{" "}
            <EvidenceRefs ids={rca.evidence.filter((e) => e.service === outsideRoot).map((e) => e.id)} empty="không có bằng chứng gắn service này" />
          </span>
        </div>
      ) : null}
      {lean ? (
        <div className="flex gap-2 rounded-lg border border-dashed border-warning/60 bg-warning/5 p-3 text-sm">
          <CircleHelpIcon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <span>{lean.sentence}</span>
        </div>
      ) : null}
      <p className="flex gap-2 rounded-lg bg-info/5 p-3 text-sm">
        <InfoIcon className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
        <span>
          <span className="font-semibold">Điểm thống kê ≠ kết luận.</span> Điểm (tầng thống kê, không LLM) đo mức bất thường của
          từng service; service chịu lỗi lan truyền thường bất thường mạnh hơn nguồn lỗi. Agent kiểm từng nghi phạm và chọn
          theo bằng chứng + topology.
          {rows.length ? (
            <>
              {" "}
              Phương pháp đã chạy: <span className="font-medium">{[...new Set([...scores.values()].map((x) => x.method))].join(", ")}</span>
              ; điểm là thang thô nên hiện dạng so sánh (rê chuột xem số thô).
            </>
          ) : null}
          {rca.trace_url?.startsWith("https://") ? (
            <>
              {" "}
              <a href={rca.trace_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-link">
                Các bước agent trên Langfuse
                <ExternalLinkIcon className="size-3.5" aria-hidden />
              </a>
            </>
          ) : null}
        </span>
      </p>
      {rows.length ? (
        <div className="overflow-x-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/60 hover:bg-muted/60">
                <TableHead className="w-14 pl-3 text-xs text-muted-foreground" title="Hạng của tầng thống kê">
                  Hạng
                </TableHead>
                {hasRanking ? (
                  <TableHead className="w-20 text-xs text-muted-foreground" title="Thứ tự cuối của agent (rca.ranking)">
                    Agent xếp
                  </TableHead>
                ) : null}
                <TableHead className="text-xs text-muted-foreground">Service</TableHead>
                <TableHead className="w-40 text-right text-xs text-muted-foreground" title="Điểm thô của phương pháp thống kê, chỉ so sánh giữa các service">
                  Điểm
                </TableHead>
                <TableHead className="w-36 text-xs text-muted-foreground">Bất thường từ</TableHead>
                <TableHead className="min-w-64 pr-3 text-xs text-muted-foreground">Kết luận của agent</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((s) => {
                const v = verdictFor(rca, s.service);
                const root = v.kind === "root";
                return (
                  <TableRow key={s.service} className={cn(root && "bg-critical/5 hover:bg-critical/10")}>
                    <TableCell className="pl-3 tabular-nums">{s.rank}</TableCell>
                    {hasRanking ? (
                      <TableCell className="tabular-nums">
                        <AgentRankCell r={agentRankFor(rca, s.service, s.rank)} />
                      </TableCell>
                    ) : null}
                    <TableCell className="min-w-44">
                      <span className={cn("font-mono text-sm", root && "font-semibold text-critical")}>{s.service}</span>
                      <div className="mt-1 h-1.5 rounded-full bg-muted" aria-hidden>
                        <div
                          className={cn("h-1.5 rounded-full", root ? "bg-critical" : "bg-primary/50")}
                          style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }}
                        />
                      </div>
                      {changes.get(s.service)?.length ? <ChangeBadges changes={changes.get(s.service)!} /> : null}
                    </TableCell>
                    <TableCell className="text-right tabular-nums" title={scores.get(s.service)?.raw}>
                      {/* G6-17: điểm BARO thô (6802.0 vs 15.0) không đọc được → đọc tương đối, số thô ở tooltip */}
                      <div className="text-sm font-medium">{scores.get(s.service)?.relative ?? tidyNumber(s.score)}</div>
                      <div className="text-xs text-muted-foreground">{scores.get(s.service)?.method}</div>
                    </TableCell>
                    <TableCell className="text-sm whitespace-nowrap tabular-nums">
                      <DateTime iso={s.first_anomaly_at} />
                    </TableCell>
                    <TableCell className="pr-3 text-sm whitespace-normal">
                      {v.kind === "root" ? (
                        <span className="inline-flex items-center gap-1.5 font-medium text-critical">
                          <CrosshairIcon className="size-4" aria-hidden />
                          Nguyên nhân gốc
                        </span>
                      ) : v.kind === "ruled_out" ? (
                        <span>
                          <span className="font-medium">Đã loại:</span> <EvidenceText text={v.reason} />
                          {v.evidenceIds.length ? <EvidenceRefs ids={v.evidenceIds} className="ml-1" /> : null}
                        </span>
                      ) : lean?.service === s.service ? (
                        <span className="inline-flex items-center gap-1.5 text-warning">
                          <CircleHelpIcon className="size-4" aria-hidden />
                          Agent nghiêng về, chưa được chấp nhận
                        </span>
                      ) : (
                        <span className="text-muted-foreground">Agent không nêu</span>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      ) : (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">Tầng thống kê không thấy service bất thường.</p>
      )}
      {outside.length ? (
        <section className="space-y-2">
          <h3 className="text-sm font-semibold">Đã loại ngoài top-5</h3>
          <ul className="space-y-2">
            {outside.map((r) => (
              <li key={r.service} className="flex gap-2 rounded-lg border p-3 text-sm">
                <CircleSlashIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                <span>
                  <span className="font-mono font-semibold">{r.service}</span>: <EvidenceText text={r.reason} />
                  {r.evidence_ids.length ? <EvidenceRefs ids={r.evidence_ids} className="ml-1" /> : null}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
