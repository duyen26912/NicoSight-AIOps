// "Kết luận của AI" (MVP-12, wireframe 2.4): root service, fault type, độ tin cậy, đường lan truyền, nguồn evidence,
// top-5 nghi phạm kèm điểm BARO, giả thuyết đã loại — hoặc khung Không chắc + lý do khi confidence = uncertain.
//  - RcaStats: 4 KPI gọn ở đầu trang (thấy ngay không cần cuộn).
//  - RcaAnalysis: nội dung tab "Phân tích AI".
import {
  BellRingIcon,
  BugIcon,
  CircleHelpIcon,
  CircleSlashIcon,
  CrosshairIcon,
  ExternalLinkIcon,
  GaugeIcon,
  LoaderCircleIcon,
  SparklesIcon,
  UserRoundCogIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import {
  confidenceWithGloss,
  EVIDENCE_SOURCE_LABEL,
  FAULT_TYPE_LABEL,
  formatDateTime,
  NO_ACTION_REASON_LABEL,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { StatCard } from "@/components/stat-card";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { IncidentDetail, IncidentStatus, RCAResult, Suspect } from "@/lib/types";
import { cn } from "@/lib/utils";

import { PropagationPath, SectionTitle } from "./evidence-cards";

const fmt = (n: number | undefined) => (n === undefined ? "—" : n.toFixed(2));

// ---------------- KPI đầu trang ----------------

/**
 * Giá trị chữ dài (tên service, loại lỗi): nhỏ hơn text-3xl nhưng cùng line-height 2.25rem → thẻ cao bằng thẻ số.
 * text-lg chữ thường (không mono) vừa tên service dài nhất của boutique (~21 ký tự, vd. productcatalogservice) trong
 * bề rộng thẻ 4 cột; dài hơn nữa thì cắt "…" và xem đủ qua tooltip.
 */
const TEXT_VALUE = "truncate text-lg leading-9";

export function RcaStats({ incident }: { incident: IncidentDetail }) {
  const rca = incident.rca;
  const uncertain = rca?.confidence === "uncertain";
  const running = !rca && (incident.status === "new" || incident.status === "diagnosing");
  const sources = [...new Set(incident.alerts.map((a) => a.source))];
  const evidenceSources = rca ? [...new Set(rca.evidence.map((e) => e.source))] : [];
  // Cùng kích thước / lưới với 4 thẻ KPI ở danh sách incident (app/incidents/kpi-cards.tsx): StatCard mặc định,
  // gap-4 · sm:2 cột · xl:4 cột. Giá trị dạng chữ dài dùng cỡ nhỏ hơn nhưng giữ line-height của text-3xl (leading-9)
  // để chiều cao thẻ không đổi; tràn thì cắt "…" và xem đủ qua tooltip.
  return (
    <section aria-label="Tóm tắt chẩn đoán" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Nguyên nhân gốc"
        icon={CrosshairIcon}
        tone={rca?.root_cause ? "critical" : "neutral"}
        valueClassName={TEXT_VALUE}
        value={<span title={rca?.root_cause ?? undefined}>{rca?.root_cause ?? "—"}</span>}
        footnote={running ? "Đang chờ chẩn đoán…" : rca ? `Chế độ ${rca.mode}` : "Chưa có kết quả chẩn đoán"}
      />
      <StatCard
        label="Loại sự cố"
        icon={BugIcon}
        tone="high"
        valueClassName={TEXT_VALUE}
        value={<span title={rca?.fault_type ? FAULT_TYPE_LABEL[rca.fault_type] : undefined}>{rca?.fault_type ? FAULT_TYPE_LABEL[rca.fault_type] : "—"}</span>}
        footnote={evidenceSources.length ? `Bằng chứng: ${evidenceSources.map((s) => EVIDENCE_SOURCE_LABEL[s].toLowerCase()).join(", ")}` : undefined}
      />
      <StatCard
        label="Độ tin cậy"
        icon={GaugeIcon}
        tone={!rca ? "neutral" : uncertain ? "warning" : rca.confidence === "high" ? "success" : "info"}
        // Cùng cỡ / độ đậm / kiểu chữ với giá trị "Loại sự cố" (TEXT_VALUE), một dòng: "Medium (Trung bình)".
        valueClassName={TEXT_VALUE}
        value={
          <span className={cn(uncertain && "text-warning")} title={rca ? confidenceWithGloss(rca.confidence) : undefined}>
            {rca ? confidenceWithGloss(rca.confidence) : "—"}
          </span>
        }
        footnote={rca && rca.runs.length > 1 ? `${rca.runs.length} lần chạy` : rca ? "Luật 3 lần chạy" : undefined}
      />
      <StatCard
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

/**
 * TOP-5 NGHI PHẠM (cột trái, 75%): đủ các service tầng thống kê trả (tối đa 5), cột Rank · Service · Điểm · BARO ·
 * Bất thường từ, thanh điểm tương đối. Nghi phạm đứng đầu (rank 1) được làm nổi bật (nền + chữ đậm + thanh đỏ).
 */
function SuspectsTable({ suspects, root }: { suspects: Suspect[]; root: string | null }) {
  const max = Math.max(...suspects.map((s) => s.score), 0) || 1;
  const rows = [...suspects].sort((a, b) => a.rank - b.rank);
  const topService = rows[0]?.service;
  return (
    <section className="min-w-0">
      <SectionTitle>5 nghi phạm hàng đầu</SectionTitle>
      <div className="overflow-hidden rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/60 hover:bg-muted/60">
              <TableHead className="w-14 pl-3 text-xs text-muted-foreground">Hạng</TableHead>
              <TableHead className="text-xs text-muted-foreground">Service</TableHead>
              <TableHead className="w-20 text-right text-xs text-muted-foreground">Điểm</TableHead>
              <TableHead className="w-20 text-right text-xs text-muted-foreground">BARO</TableHead>
              <TableHead className="w-40 pr-3 text-xs text-muted-foreground">Bất thường từ</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((s) => {
              const top = s.service === topService;
              return (
                <TableRow
                  key={s.service}
                  data-top={top || undefined}
                  className={cn(top && "bg-critical/5 hover:bg-critical/10")}
                >
                  <TableCell className="pl-3 tabular-nums">
                    <span
                      className={cn(
                        "inline-flex size-6 items-center justify-center rounded-full text-xs font-semibold",
                        top ? "bg-critical text-critical-foreground" : "bg-muted text-muted-foreground",
                      )}
                    >
                      {s.rank}
                    </span>
                  </TableCell>
                  <TableCell className="min-w-44">
                    <div className="flex flex-wrap items-center gap-x-2">
                      <span className={cn("font-mono text-sm", top && "font-semibold text-critical")}>{s.service}</span>
                      {/* Root cause do agent kết luận có thể khác hạng 1 của tầng thống kê: đánh dấu riêng. */}
                      {s.service === root && !top ? (
                        <span className="text-[11px] font-medium text-critical">(nguyên nhân gốc)</span>
                      ) : null}
                    </div>
                    <div className="mt-1 h-1.5 rounded-full bg-muted" aria-hidden>
                      <div
                        className={cn("h-1.5 rounded-full", top ? "bg-critical" : "bg-primary/50")}
                        style={{ width: `${Math.max(4, (s.score / max) * 100)}%` }}
                      />
                    </div>
                  </TableCell>
                  <TableCell className={cn("text-right tabular-nums", top && "font-semibold")}>{fmt(s.score)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmt(s.per_method.baro)}</TableCell>
                  <TableCell className="pr-3 text-sm whitespace-nowrap tabular-nums">
                    {s.first_anomaly_at ? formatDateTime(s.first_anomaly_at) : "—"}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

/** Một dòng của bảng thông tin chẩn đoán: nhãn trái, giá trị phải, cỡ chữ nhỏ cho cột hẹp 25%. */
function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 px-3 py-2 text-xs">
      <dt className="shrink-0 text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-right font-medium wrap-break-word">{children}</dd>
    </div>
  );
}

/** THÔNG TIN CHẨN ĐOÁN (cột phải, 25%): đúng 6 trường, lấy thẳng từ `rca` của GET /incidents/{id}. */
function DiagnosisInfo({ rca }: { rca: RCAResult }) {
  const sources = [...new Set(rca.evidence.map((e) => e.source))];
  const diagnosedAt = rca.finished_at ?? rca.started_at;
  return (
    <section className="min-w-0">
      <SectionTitle>Thông tin chẩn đoán</SectionTitle>
      <dl className="divide-y rounded-lg border">
        <Meta label="Nguồn bằng chứng">
          {sources.length ? (
            <>
              {sources.map((s) => EVIDENCE_SOURCE_LABEL[s].toLowerCase()).join(", ")}
              <span className="font-normal text-muted-foreground"> ({rca.evidence.length})</span>
            </>
          ) : (
            "—"
          )}
        </Meta>
        <Meta label="Model">
          <span className="font-mono">{rca.model}</span>
        </Meta>
        <Meta label="Thời gian, chi phí">
          <span className="tabular-nums">
            {rca.elapsed_s.toFixed(1)} s · ${rca.cost_usd.toFixed(3)}
          </span>
        </Meta>
        <Meta label="Chế độ">{rca.mode}</Meta>
        <Meta label="Thời điểm chẩn đoán">
          <span className="tabular-nums">{diagnosedAt ? formatDateTime(diagnosedAt) : "—"}</span>
        </Meta>
        <Meta label="Số lần chạy">
          <span className="tabular-nums">{rca.runs.length ? `${rca.runs.length} lần` : "—"}</span>
        </Meta>
      </dl>
      {/* Các bước agent chỉ có trên Langfuse (spec §6): link phụ dưới bảng, ẩn khi tracing tắt. */}
      {rca.trace_url?.startsWith("https://") ? (
        <a
          href={rca.trace_url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 inline-flex items-center gap-1 text-xs text-primary underline-offset-4 hover:underline"
        >
          Xem các bước agent trên Langfuse
          <ExternalLinkIcon className="size-3.5" aria-hidden />
        </a>
      ) : null}
    </section>
  );
}

/** GIẢ THUYẾT ĐÃ LOẠI (100% chiều rộng, dưới 2 cột): mỗi service một card xếp ngang — tên, lý do, Evidence ID. */
function RuledOutCards({ items }: { items: RCAResult["ruled_out"] }) {
  return (
    <section>
      <SectionTitle>Giả thuyết đã loại</SectionTitle>
      {items.length ? (
        <ul className="grid gap-3 @xl:grid-cols-2 @4xl:grid-cols-3">
          {items.map((r) => (
            <li key={r.service} className="flex flex-col gap-2 rounded-lg border bg-card p-3">
              <p className="flex items-center gap-2">
                <CircleSlashIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                <span className="truncate font-mono text-sm font-semibold" title={r.service}>
                  {r.service}
                </span>
              </p>
              <p className="text-sm text-foreground">{r.reason}</p>
              <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-xs text-muted-foreground">Bằng chứng:</span>
                {r.evidence_ids.length ? (
                  r.evidence_ids.map((id) => (
                    <Badge key={id} variant="outline" className="font-mono">
                      {id}
                    </Badge>
                  ))
                ) : (
                  <span className="text-xs text-muted-foreground">—</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">Agent không loại giả thuyết nào.</p>
      )}
    </section>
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

/** G5-20: kết luận chắc nhưng không có thao tác an toàn trong allowlist. Tông thông tin, không dùng style cảnh báo của "Không chắc". */
export function NoActionBox({ rca }: { rca: RCAResult }) {
  const na = rca.no_action;
  if (!na) return null;
  return (
    <div className="rounded-lg border border-info/30 bg-info/5 p-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-info">
        <UserRoundCogIcon className="size-4" aria-hidden />
        Đã xác định nguyên nhân · Không có thao tác an toàn trong allowlist
      </p>
      <p className="mt-1 text-xs font-medium text-muted-foreground">{NO_ACTION_REASON_LABEL[na.reason] ?? na.reason}</p>
      <p className="mt-2 leading-relaxed text-foreground">{na.explanation}</p>
      {na.suggested_steps.length ? (
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-foreground">
          {na.suggested_steps.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      ) : null}
      {na.handoff ? (
        <p className="mt-2">
          <span className="text-muted-foreground">Chuyển cho:</span> <span className="font-medium">{na.handoff}</span>
        </p>
      ) : null}
      {na.source === "system" ? <p className="mt-2 text-xs text-muted-foreground">Hệ thống chặn / lọc: gợi ý do hệ thống điền.</p> : null}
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

  // Bố cục tab Phân tích AI:
  //   [kết luận AI] [đường lan truyền]                         — trên cùng, giữ nguyên
  //   [TOP-5 NGHI PHẠM 75%] | [THÔNG TIN CHẨN ĐOÁN 25%]         — giữa (card Tabs < 56rem: xếp dọc)
  //   [GIẢ THUYẾT ĐÃ LOẠI — card ngang, 100%]                   — dưới cả hai cột
  return (
    <div className="space-y-5 p-4">
      {uncertain ? <UncertainBox rca={rca} /> : null}
      {!uncertain && rca.no_action ? <NoActionBox rca={rca} /> : null}
      {rca.summary ? (
        <p className="rounded-lg bg-accent/60 p-3 text-sm leading-relaxed text-foreground">
          <SparklesIcon className="mr-1.5 inline size-4 align-[-3px] text-primary" aria-hidden />
          {rca.summary}
        </p>
      ) : null}
      <PropagationPath incident={incident} />

      {/* Theo bề rộng card Tabs (@container ở incident-detail.tsx), không theo màn hình: cột chính hẹp lại khi có cột
          Đề xuất bên phải. */}
      <div className="grid gap-5 @4xl:grid-cols-[minmax(0,3fr)_minmax(0,1fr)]">
        {rca.top5.length ? (
          <SuspectsTable suspects={rca.top5} root={rca.root_cause} />
        ) : (
          <section className="min-w-0">
            <SectionTitle>5 nghi phạm hàng đầu</SectionTitle>
            <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
              Tầng thống kê không thấy service bất thường.
            </p>
          </section>
        )}
        <DiagnosisInfo rca={rca} />
      </div>

      <RuledOutCards items={rca.ruled_out} />
    </div>
  );
}
