// "Kết luận của AI" (MVP-12, wireframe 2.4): tóm tắt, đường lan truyền, thông tin chẩn đoán — hoặc khung Không chắc +
// lý do khi confidence = uncertain. G5-22: bỏ 4 KPI đầu trang (thay bằng dòng tiêu đề + tab Tổng quan), top-5 nghi phạm
// và giả thuyết đã loại chuyển sang tab "Top-5 & đã loại" (suspects-panel.tsx).
// G6-17: khối "Kết luận" đầu tab (root cause, loại lỗi, độ tin cậy, chip bằng chứng của runs[0]), id trong summary
// bấm được, số liệu runs[0] (token / vòng / lời gọi tool), chế độ dịch sang tiếng Việt.
import { CircleHelpIcon, InfoIcon, LoaderCircleIcon, ShieldAlertIcon, SparklesIcon, UserRoundCogIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { DateTime } from "@/components/date-time";
import { ConfidenceBadge } from "@/components/incident-badges";
import {
  EVIDENCE_SOURCE_LABEL,
  FAULT_TYPE_LABEL,
  NO_ACTION_REASON_LABEL,
  UNCERTAIN_REASON_LABEL,
} from "@/components/incident-display";
import { EmptyState } from "@/components/states/empty-state";
import type { IncidentDetail, IncidentStatus, RCAResult } from "@/lib/types";

import { PropagationPath } from "./evidence-cards";
import { EvidenceRefs, EvidenceText } from "./evidence-ref";
import { firstRun, MODE_LABEL, uncertainLean } from "./evidence-refs";
import { LangfuseLink } from "./source-links";
import { formatDuration } from "./trace";
import { verifierFromRca } from "./verifier";
import { VerifierBox } from "./verifier-box";

// ---------------- Tab Phân tích AI ----------------

/** Một dòng của bảng thông tin chẩn đoán: nhãn trái phụ, giá trị phải chính. */
function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 px-3 py-2">
      <dt className="shrink-0 text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-right text-sm font-medium text-foreground wrap-break-word">{children}</dd>
    </div>
  );
}

/** THÔNG TIN CHẨN ĐOÁN: lấy thẳng từ `rca` của GET /incidents/{id} (+ số liệu của runs[0] nếu có). */
function DiagnosisInfo({ rca }: { rca: RCAResult }) {
  const sources = [...new Set(rca.evidence.map((e) => e.source))];
  const run = firstRun(rca);
  const usage = [
    run?.tokens != null ? `${run.tokens.toLocaleString("vi-VN")} token` : null,
    run?.iterations != null ? `${run.iterations} vòng` : null,
    run?.toolCalls != null ? `${run.toolCalls} lời gọi tool` : null,
  ].filter(Boolean);
  return (
    <section className="flex min-w-0 flex-col space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <InfoIcon className="size-4 shrink-0 text-primary" aria-hidden />
          Thông tin chẩn đoán
        </h3>
        <LangfuseLink url={rca.trace_url} className="-mr-2" />
      </div>
      <dl className="flex flex-1 flex-col divide-y rounded-lg border bg-card @4xl:[&>div]:flex-1 @4xl:[&>div]:items-center">
        {/* G6-17: mọi loại bằng chứng đã lưu; nguồn được tính cho độ tin cậy xem hộp Verifier */}
        <Meta label="Bằng chứng đã lưu">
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
            {formatDuration(rca.elapsed_s * 1000)} · ${rca.cost_usd.toFixed(3)}
          </span>
        </Meta>
        {usage.length ? (
          <Meta label="Lần chạy đầu">
            <span className="tabular-nums">{usage.join(" · ")}</span>
          </Meta>
        ) : null}
        <Meta label="Chế độ">{MODE_LABEL[rca.mode] ?? rca.mode}</Meta>
        {/* Chưa có finished_at thì nói rõ là giờ bắt đầu, không lặng lẽ thay. */}
        <Meta label={rca.finished_at ? "Chẩn đoán xong lúc" : "Bắt đầu chẩn đoán"}>
          <span className="tabular-nums">
            {rca.finished_at ? (
              <DateTime iso={rca.finished_at} />
            ) : rca.started_at ? (
              <>
                <DateTime iso={rca.started_at} /> (chưa ghi lúc xong)
              </>
            ) : (
              "—"
            )}
          </span>
        </Meta>
        <Meta label="Số lần chạy">
          <span className="tabular-nums">{rca.runs.length ? `${rca.runs.length} lần` : "—"}</span>
        </Meta>
      </dl>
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

export function UncertainBox({ rca }: { rca: RCAResult }) {
  const lean = uncertainLean(rca);
  return (
    <div className="rounded-lg border border-dashed border-warning/60 bg-warning/5 p-3 text-warning">
      <p className="flex items-center gap-2 font-semibold">
        <CircleHelpIcon className="size-4" aria-hidden />
        Không chắc
      </p>
      <p className="mt-1">
        {rca.uncertain_reason ? UNCERTAIN_REASON_LABEL[rca.uncertain_reason] : "Agent không đủ căn cứ để kết luận."}
      </p>
      {lean ? <p className="mt-1 text-foreground">{lean.sentence}</p> : null}
      <p className="mt-2 text-xs opacity-80">
        Không có đề xuất tự động. SRE điều tra tiếp và có thể tự tạo đề xuất trong danh sách thao tác cho phép.
      </p>
    </div>
  );
}

/** Audit log lọc theo incident + bị chặn: nơi ghi lý do policy chặn (G6-17). */
export const blockedAuditHref = (incidentId: string) => `/audit?q=${encodeURIComponent(incidentId)}&outcome=blocked`;

/** G5-20: kết luận chắc nhưng không có thao tác an toàn trong allowlist. Tông thông tin, không dùng style cảnh báo của "Không chắc".
 *  `incidentId`: có thì `policy_blocked` kèm link tới audit log của incident. */
export function NoActionBox({ rca, incidentId }: { rca: RCAResult; incidentId?: string }) {
  const na = rca.no_action;
  if (!na) return null;
  return (
    <div className="rounded-lg border border-info/30 bg-info/5 p-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-info">
        <UserRoundCogIcon className="size-4" aria-hidden />
        Đã xác định nguyên nhân · Không có thao tác an toàn trong allowlist
      </p>
      <p className="mt-(--title-gap) text-xs font-medium text-muted-foreground">{NO_ACTION_REASON_LABEL[na.reason] ?? na.reason}</p>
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
      <p className="mt-2 text-xs text-muted-foreground">
        {na.source === "system" ? "Hệ thống chặn / lọc: gợi ý do hệ thống điền." : "Nguồn: AI (agent tự nêu)."}
      </p>
      {na.reason === "policy_blocked" && incidentId ? (
        <Link href={blockedAuditHref(incidentId)} className="mt-1 inline-flex items-center gap-1 text-xs text-link">
          <ShieldAlertIcon className="size-3.5" aria-hidden />
          Xem lần bị chặn trong audit log
        </Link>
      ) : null}
    </div>
  );
}

/** Khối "Kết luận" đầu tab: nguyên nhân gốc · loại lỗi · độ tin cậy · bằng chứng agent trích (bấm được). */
function Conclusion({ rca, cited }: { rca: RCAResult; cited: string[] }) {
  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
        <SparklesIcon className="size-4 shrink-0 text-primary" aria-hidden />
        Kết luận
      </h3>
      <div className="rounded-lg border bg-card p-3.5">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="font-mono text-base font-semibold text-critical">{rca.root_cause ?? "—"}</span>
          {rca.fault_type ? <span className="text-sm font-medium text-muted-foreground">{FAULT_TYPE_LABEL[rca.fault_type]}</span> : null}
          <ConfidenceBadge confidence={rca.confidence} />
        </div>
        <p className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="font-medium text-muted-foreground">Bằng chứng agent trích:</span>
          <EvidenceRefs ids={cited} empty={<span className="text-muted-foreground">không có</span>} />
        </p>
      </div>
    </section>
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
  const run = firstRun(rca);
  // Chip bằng chứng của kết luận: id agent trích ở lần chạy đầu; RCA cũ không có runs thì dùng sổ đã kiểm.
  const cited = run?.evidenceIds.length ? run.evidenceIds : rca.evidence.map((e) => e.id);

  // Bố cục tab Phân tích AI (G5-22: top-5 + đã loại chuyển sang tab "Top-5 & đã loại"):
  //   [kết luận AI] [đường lan truyền] / [THÔNG TIN CHẨN ĐOÁN]
  return (
    <div className="space-y-5 p-4">
      {uncertain ? <UncertainBox rca={rca} /> : <Conclusion rca={rca} cited={cited} />}
      {!uncertain && rca.no_action ? <NoActionBox rca={rca} incidentId={incident.id} /> : null}
      {rca.summary ? (
        <p className="rounded-lg border bg-card p-3.5 text-sm leading-relaxed text-foreground">
          <SparklesIcon className="mr-1.5 inline size-4 align-[-3px] text-primary" aria-hidden />
          <EvidenceText text={rca.summary} unverified="separate" />
        </p>
      ) : null}
      <PropagationPath incident={incident} />
      {/* G6-17 (chủ đề B): Verifier và Thông tin chẩn đoán đặt 2 cột bằng nhau; RCA cũ không có verification thì chỉ hiện Thông tin chẩn đoán. */}
      {rca.verification ? (
        <div className="grid gap-6 @4xl:grid-cols-2">
          <VerifierBox view={verifierFromRca(rca.verification)} />
          <DiagnosisInfo rca={rca} />
        </div>
      ) : (
        <div className="@4xl:max-w-[calc(50%-0.75rem)]">
          <DiagnosisInfo rca={rca} />
        </div>
      )}
    </div>
  );
}
