"use client";

// Hộp "Verifier" (G6-17, chủ đề B): Verifier (code, không LLM) đã giữ / bỏ gì và vì sao. Dùng ở tab Phân tích AI
// (`rca.verification`) và chặng Verifier của tab Quá trình chẩn đoán (output bước `grounding`). Chỉ hiển thị điều
// backend đã quyết; dữ liệu cũ thiếu trường nào thì ẩn dòng đó.
import { CircleCheckIcon, CircleMinusIcon, CircleXIcon, ShieldCheckIcon } from "lucide-react";
import type { ReactNode } from "react";

import { EVIDENCE_SOURCE_LABEL, UNCERTAIN_REASON_LABEL } from "@/components/incident-display";
import type { EvidenceSource, UncertainReason } from "@/lib/types";
import { cn } from "@/lib/utils";

import { EvidenceRefs } from "./evidence-ref";
import { droppedGroups, type DropReasonView, type VerifierView } from "./verifier";

const REASON_LABEL: Record<DropReasonView, { label: string; title: string; missing: "strike" | "muted" }> = {
  missing: { label: "không có trong sổ (bịa)", title: "không có trong sổ bằng chứng, Verifier bỏ", missing: "strike" },
  out_of_window: {
    label: "có thật nhưng ngoài cửa sổ của incident",
    title: "có trong sổ nhưng thời điểm ngoài cửa sổ của incident, Verifier không tính",
    missing: "muted",
  },
  unknown: {
    label: "không có trong sổ hoặc ngoài cửa sổ",
    title: "Verifier bỏ (lần chẩn đoán này chưa ghi lý do)",
    missing: "strike",
  },
};

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 px-3 py-2 sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-3">
      <dt>
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        {hint ? <span className="block text-xs text-muted-foreground/80">{hint}</span> : null}
      </dt>
      <dd className="min-w-0 text-sm font-medium text-foreground">{children}</dd>
    </div>
  );
}

function Check({ ok, children }: { ok: boolean | null; children: ReactNode }) {
  const Icon = ok === null ? CircleMinusIcon : ok ? CircleCheckIcon : CircleXIcon;
  return (
    <span className="inline-flex items-start gap-1.5">
      <Icon
        className={cn("mt-0.5 size-4 shrink-0", ok === null ? "text-muted-foreground" : ok ? "text-success" : "text-destructive")}
        aria-label={ok === null ? "Không áp dụng" : ok ? "Đạt" : "Không đạt"}
      />
      <span className="min-w-0">{children}</span>
    </span>
  );
}

const sourceLabel = (s: string) => EVIDENCE_SOURCE_LABEL[s as EvidenceSource]?.toLowerCase() ?? s;

/** Các dòng của hộp Verifier (thẻ `<dl>` có viền). `extra`: dòng riêng của nơi dùng (vd. trích dẫn ở trace). */
export function VerifierRows({ view, extra, className }: { view: VerifierView; extra?: ReactNode; className?: string }) {
  const groups = droppedGroups(view.dropped);
  const hidden = view.groundedTotal - view.grounded.length;
  return (
    <dl className={cn("divide-y rounded-lg border bg-card", className)}>
      {view.sources ? (
        <Row label="Nguồn tính cho độ tin cậy" hint={`Cần ≥ ${view.sourcesRequired} nguồn quan sát: metrics, logs, traces`}>
          <Check ok={view.sources.length >= view.sourcesRequired}>
            {view.sources.length ? view.sources.map(sourceLabel).join(", ") : "chưa có nguồn nào"}{" "}
            <span className="text-muted-foreground tabular-nums">
              ({view.sources.length}/{view.sourcesRequired})
            </span>
          </Check>
        </Row>
      ) : null}
      {view.path ? (
        <Row label="Đường lan truyền" hint="Mỗi cạnh phải có cạnh gọi trong topology">
          {view.path === "unchecked" ? (
            <Check ok={null}>Không kiểm: agent không nêu root cause / đường lan truyền</Check>
          ) : view.path === "valid" ? (
            <Check ok>Khớp topology</Check>
          ) : (
            <Check ok={false}>
              {view.badEdges.length ? (
                <ul className="space-y-0.5">
                  {view.badEdges.map((e) => (
                    <li key={`${e.caller}-${e.callee}`}>
                      <span className="font-mono text-xs">{e.caller}</span> gọi{" "}
                      <span className="font-mono text-xs">{e.callee}</span>
                      <span className="text-muted-foreground">: không có trong topology</span>
                    </li>
                  ))}
                </ul>
              ) : (
                "Root cause không có trong topology và không có bằng chứng riêng"
              )}
            </Check>
          )}
        </Row>
      ) : null}
      <Row label="Bằng chứng được giữ">
        <EvidenceRefs ids={view.grounded} missing="muted" empty={<span className="text-muted-foreground">Không có</span>} />
        {hidden > 0 ? <span className="ml-1 text-xs text-muted-foreground">và {hidden} ID khác (không ghi trong trace)</span> : null}
      </Row>
      {view.ruledOutGrounded.length ? (
        <Row label="ID của lý do loại trừ được giữ">
          <EvidenceRefs ids={view.ruledOutGrounded} missing="muted" />
        </Row>
      ) : null}
      <Row label="Bằng chứng bị bỏ">
        {groups.length ? (
          <ul className="space-y-1">
            {groups.map((g) => {
              const meta = REASON_LABEL[g.reason];
              return (
                <li key={`${g.scope}-${g.reason}`} className="flex flex-wrap items-center gap-1.5">
                  <EvidenceRefs ids={g.ids} missing={meta.missing} missingTitle={meta.title} />
                  <span className="text-xs text-muted-foreground">
                    {meta.label}
                    {g.scope === "ruled_out" ? ", ở lý do loại trừ" : ""}
                  </span>
                </li>
              );
            })}
          </ul>
        ) : (
          <span className="text-muted-foreground">Không có</span>
        )}
      </Row>
      {view.droppedRefs.length ? (
        <Row label="Trích dẫn bị bỏ" hint="Tài liệu không được tra ra trong lần chạy">
          <span className="font-mono text-xs [overflow-wrap:anywhere]">{view.droppedRefs.join(", ")}</span>
        </Row>
      ) : null}
      {extra}
    </dl>
  );
}

/** Câu kết luận của luật Verifier; null khi không rõ. */
export function ruleVerdict(view: VerifierView): { ok: boolean; text: string } | null {
  if (view.ruleReason) {
    return { ok: false, text: UNCERTAIN_REASON_LABEL[view.ruleReason as UncertainReason] ?? view.ruleReason };
  }
  return view.sources ? { ok: true, text: "Đạt luật nguồn và đường lan truyền" } : null;
}

/** Hộp Verifier của tab Phân tích AI. */
export function VerifierBox({ view, className }: { view: VerifierView; className?: string }) {
  const verdict = ruleVerdict(view);
  return (
    <section className={cn("flex min-w-0 flex-col space-y-3", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <ShieldCheckIcon className="size-4 shrink-0 text-primary" aria-hidden />
          Verifier
        </h3>
        {verdict ? <span className={cn("text-xs font-medium", verdict.ok ? "text-success" : "text-warning")}>{verdict.text}</span> : null}
      </div>
      <VerifierRows view={view} className="flex flex-1 flex-col @4xl:[&>div]:flex-1 @4xl:[&>div]:content-center" />
    </section>
  );
}
