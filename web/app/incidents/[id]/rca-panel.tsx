// "Kết luận của AI" (MVP-12, wireframe 2.4): tóm tắt, đường lan truyền, thông tin chẩn đoán — hoặc khung Không chắc +
// lý do khi confidence = uncertain. G5-22: bỏ 4 KPI đầu trang (thay bằng dòng tiêu đề + tab Tổng quan), top-5 nghi phạm
// và giả thuyết đã loại chuyển sang tab "Top-5 & đã loại" (suspects-panel.tsx).
import { CircleHelpIcon, ExternalLinkIcon, LoaderCircleIcon, SparklesIcon, UserRoundCogIcon } from "lucide-react";
import type { ReactNode } from "react";

import {
  EVIDENCE_SOURCE_LABEL,
  formatDateTime,
  NO_ACTION_REASON_LABEL,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import type { IncidentDetail, IncidentStatus, RCAResult } from "@/lib/types";

import { PropagationPath, SectionTitle } from "./evidence-cards";

// ---------------- Tab Phân tích AI ----------------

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

  // Bố cục tab Phân tích AI (G5-22: top-5 + đã loại chuyển sang tab "Top-5 & đã loại"):
  //   [kết luận AI] [đường lan truyền] / [THÔNG TIN CHẨN ĐOÁN]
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
      <div className="max-w-xl">
        <DiagnosisInfo rca={rca} />
      </div>
    </div>
  );
}
