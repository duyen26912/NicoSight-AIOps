// "Kết luận của AI" (MVP-12, wireframe 2.4): root service, fault type, độ tin cậy, đường lan truyền, nguồn evidence,
// top-5 nghi phạm kèm điểm BARO, giả thuyết đã loại — hoặc khung Không chắc + lý do khi confidence = uncertain.
//  - RcaStats: 4 KPI gọn ở đầu trang (thấy ngay không cần cuộn).
//  - RcaAnalysis: nội dung tab "Phân tích AI".
import { BellRingIcon, BugIcon, CircleHelpIcon, CrosshairIcon, ExternalLinkIcon, GaugeIcon, LoaderCircleIcon, SparklesIcon } from "lucide-react";
import type { ReactNode } from "react";

import {
  CONFIDENCE_LABEL,
  EVIDENCE_SOURCE_LABEL,
  FAULT_TYPE_LABEL,
  formatDateTime,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { StatCard } from "@/components/stat-card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { IncidentDetail, IncidentStatus, RCAResult, Suspect } from "@/lib/types";
import { cn } from "@/lib/utils";

import { EmptyState, PropagationPath, SectionTitle } from "./evidence-cards";

const fmt = (n: number | undefined) => (n === undefined ? "—" : n.toFixed(2));

// ---------------- KPI đầu trang ----------------

export function RcaStats({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  const uncertain = rca?.confidence === "uncertain";
  const running = !rca && (incident.status === "new" || incident.status === "diagnosing");
  const sources = [...new Set(incident.alerts.map((a) => a.source))];
  const evidenceSources = rca ? [...new Set(rca.evidence.map((e) => e.source))] : [];
  return (
    <section aria-label="Tóm tắt chẩn đoán" className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <StatCard
        size="sm"
        label="Root cause"
        icon={CrosshairIcon}
        tone={rca?.root_cause ? "critical" : "neutral"}
        value={<span className="font-mono" title={rca?.root_cause ?? undefined}>{rca?.root_cause ?? "—"}</span>}
        footnote={running ? "Đang chờ chẩn đoán…" : rca ? `Chế độ ${rca.mode}` : "Chưa có kết quả chẩn đoán"}
      />
      <StatCard
        size="sm"
        label="Fault type"
        icon={BugIcon}
        tone="high"
        value={<span title={rca?.fault_type ? FAULT_TYPE_LABEL[rca.fault_type] : undefined}>{rca?.fault_type ? FAULT_TYPE_LABEL[rca.fault_type] : "—"}</span>}
        footnote={evidenceSources.length ? `Evidence: ${evidenceSources.map((s) => EVIDENCE_SOURCE_LABEL[s].toLowerCase()).join(", ")}` : undefined}
      />
      <StatCard
        size="sm"
        label="Độ tin cậy"
        icon={GaugeIcon}
        tone={!rca ? "neutral" : uncertain ? "warning" : rca.confidence === "high" ? "success" : "info"}
        value={<span className={cn(uncertain && "text-warning")}>{rca ? CONFIDENCE_LABEL[rca.confidence] : "—"}</span>}
        footnote={rca && rca.runs.length > 1 ? `${rca.runs.length} lần chạy` : rca ? "Luật 3 lần chạy" : undefined}
      />
      <StatCard
        size="sm"
        label="Alert đã gom"
        icon={BellRingIcon}
        tone="primary"
        value={incident.alert_ids.length}
        footnote={sources.length ? `nguồn: ${sources.join(", ")}` : undefined}
      />
    </section>
  );
}

// ---------------- Tab Phân tích AI ----------------

function SuspectsTable({ suspects, root }: { suspects: Suspect[]; root: string | null }) {
  const max = Math.max(...suspects.map((s) => s.score), 0) || 1;
  return (
    <section>
      <SectionTitle>Top-5 nghi phạm</SectionTitle>
      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-8 pl-3 text-xs text-muted-foreground">#</TableHead>
              <TableHead className="text-xs text-muted-foreground">Service</TableHead>
              <TableHead className="text-right text-xs text-muted-foreground">Điểm</TableHead>
              <TableHead className="text-right text-xs text-muted-foreground">BARO</TableHead>
              <TableHead className="hidden pr-3 text-xs text-muted-foreground sm:table-cell">Bất thường từ</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {[...suspects]
              .sort((a, b) => a.rank - b.rank)
              .map((s) => (
                <TableRow key={s.service}>
                  <TableCell className="pl-3 tabular-nums">{s.rank}</TableCell>
                  <TableCell className="min-w-36">
                    <span className={cn("font-mono text-xs", s.service === root && "font-bold")}>{s.service}</span>
                    <div className="mt-1 h-1 rounded-full bg-muted" aria-hidden>
                      <div
                        className={cn("h-1 rounded-full", s.service === root ? "bg-critical" : "bg-primary/50")}
                        style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }}
                      />
                    </div>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{fmt(s.score)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmt(s.per_method.baro)}</TableCell>
                  <TableCell className="hidden pr-3 text-xs tabular-nums sm:table-cell">
                    {s.first_anomaly_at ? formatDateTime(s.first_anomaly_at) : "—"}
                  </TableCell>
                </TableRow>
              ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-right wrap-break-word">{children}</dd>
    </div>
  );
}

function NoResult({ status }: { status: IncidentStatus }) {
  const running = status === "new" || status === "diagnosing";
  return (
    <EmptyState icon={running ? LoaderCircleIcon : SparklesIcon}>
      {running
        ? "Đang chờ chẩn đoán. Kết quả sẽ tự hiện khi agent chạy xong (pipeline nền MVP-04)."
        : "Incident này chưa có kết quả chẩn đoán."}
    </EmptyState>
  );
}

function UncertainBox({ rca }: { rca: RCAResult }) {
  return (
    <div className="rounded-lg border border-dashed border-warning/60 bg-warning/5 p-3 text-warning">
      <p className="flex items-center gap-2 font-semibold">
        <CircleHelpIcon className="size-4" aria-hidden />
        Không chắc
      </p>
      <p className="mt-1">
        {rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "Agent không đủ căn cứ để kết luận."}
      </p>
      <p className="mt-2 text-xs opacity-80">
        Không có đề xuất tự động. SRE điều tra tiếp và có thể tự tạo đề xuất trong danh sách thao tác cho phép.
      </p>
    </div>
  );
}

export function RcaAnalysis({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  if (!rca) {
    return (
      <div className="space-y-4 p-4">
        <PropagationPath incident={incident} />
        <NoResult status={incident.status} />
      </div>
    );
  }
  const uncertain = rca.confidence === "uncertain";
  const sources = [...new Set(rca.evidence.map((e) => e.source))];

  return (
    <div className="space-y-5 p-4">
      {uncertain ? <UncertainBox rca={rca} /> : null}
      {rca.summary ? (
        <p className="rounded-lg bg-accent/60 p-3 text-sm leading-relaxed text-foreground">
          <SparklesIcon className="mr-1.5 inline size-4 align-[-3px] text-primary" aria-hidden />
          {rca.summary}
        </p>
      ) : null}
      <PropagationPath incident={incident} />

      <div className="grid gap-5 2xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        {rca.top5.length ? <SuspectsTable suspects={rca.top5} root={rca.root_cause} /> : null}

        <div className="space-y-5">
          {rca.ruled_out.length ? (
            <section>
              <SectionTitle>Giả thuyết đã loại</SectionTitle>
              <ul className="list-disc space-y-1 pl-5 text-sm">
                {rca.ruled_out.map((r) => (
                  <li key={r.service}>
                    <span className="font-mono text-xs">{r.service}</span>: {r.reason}
                    {r.evidence_ids.length ? <span className="text-xs text-muted-foreground"> ({r.evidence_ids.join(", ")})</span> : null}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <section>
            <SectionTitle>Thông tin chẩn đoán</SectionTitle>
            <dl className="divide-y rounded-lg border px-3">
              <Meta label="Nguồn evidence">
                {sources.length ? (
                  <>
                    {sources.map((s) => EVIDENCE_SOURCE_LABEL[s].toLowerCase()).join(", ")}
                    <span className="text-muted-foreground"> ({rca.evidence.length} mục)</span>
                  </>
                ) : (
                  "—"
                )}
              </Meta>
              <Meta label="Model">
                <span className="font-mono text-xs">{rca.model}</span>
              </Meta>
              <Meta label="Thời gian · chi phí">
                {rca.elapsed_s.toFixed(1)} s · ${rca.cost_usd.toFixed(3)}
              </Meta>
              <Meta label="Chế độ">{rca.mode}</Meta>
              {rca.trace_url?.startsWith("https://") ? (
                <Meta label="Các bước agent">
                  <a
                    href={rca.trace_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
                  >
                    Xem trace trên Langfuse
                    <ExternalLinkIcon className="size-3.5" aria-hidden />
                  </a>
                </Meta>
              ) : null}
            </dl>
          </section>
        </div>
      </div>
    </div>
  );
}
