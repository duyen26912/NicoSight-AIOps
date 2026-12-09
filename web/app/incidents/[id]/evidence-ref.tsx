"use client";

// Chip id bằng chứng dùng chung (G6-17 phần 4): mọi nơi in id m-/l-/t-/g-/c-N (kết luận, lý do loại, dòng tool,
// Verifier, checklist) đều qua đây. Id có trong sổ đã kiểm (`rca.evidence`) hoặc sổ thay đổi (`rca.changes`) → bấm mở
// tab Bằng chứng và cuộn tới card; id không có → gạch ngang + tooltip, không bấm được (LLM có thể trích id không có
// thật, nhất là ở ruled_out mà Verifier chưa kiểm). Trang chi tiết cấp `open` qua EvidenceNavProvider.
import { createContext, useContext, type ReactNode } from "react";

import { InfoHint } from "@/components/info-hint";
import type { RCAResult } from "@/lib/types";
import { cn } from "@/lib/utils";

import { partitionEvidenceText, resolveEvidenceRef, splitEvidenceText } from "./evidence-refs";
import { evidenceDisplayText } from "./readable";

interface EvidenceNav {
  rca: RCAResult | null;
  /** Mở tab Bằng chứng (nếu cần) và cuộn tới card của id. */
  open: (id: string) => void;
}

const EvidenceNavContext = createContext<EvidenceNav | null>(null);

export function EvidenceNavProvider({ rca, open, children }: EvidenceNav & { children: ReactNode }) {
  return <EvidenceNavContext.Provider value={{ rca, open }}>{children}</EvidenceNavContext.Provider>;
}

const CHIP = "inline-flex items-center rounded px-1.5 py-0.5 font-mono text-xs font-semibold";

/**
 * `missing`: cách hiện id không có trong sổ. "strike" (mặc định) cho id mà một nhận định trích dẫn (kết luận, lý do
 * loại); "muted" cho id tool đã thu nhưng agent không trích / Verifier không giữ (không phải id bịa).
 */
export function EvidenceRef({
  id,
  missing = "strike",
  missingTitle,
}: {
  id: string;
  missing?: "strike" | "muted";
  /** Tooltip riêng cho id không có trong sổ (vd. Verifier bỏ vì ngoài cửa sổ, G6-17). */
  missingTitle?: string;
}) {
  const nav = useContext(EvidenceNavContext);
  const target = resolveEvidenceRef(id, nav?.rca);
  if (target.kind === "missing") {
    const title = missingTitle ? `${id}: ${missingTitle}` :
      missing === "strike"
        ? `${id}: không có trong sổ bằng chứng đã kiểm`
        : `${id}: không có trong sổ bằng chứng đã kiểm (agent không trích hoặc Verifier không giữ)`;
    return (
      <span title={title} className={cn(CHIP, "bg-muted/50 font-normal text-muted-foreground", missing === "strike" && "line-through")}>
        {id}
        <span className="sr-only"> (không có trong sổ bằng chứng đã kiểm)</span>
      </span>
    );
  }
  const title = target.kind === "evidence" ? evidenceDisplayText(target.evidence.text) : `Thay đổi: ${target.change.text}`;
  if (!nav) return <span className={cn(CHIP, "bg-muted text-foreground")} title={title}>{id}</span>;
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        nav.open(id);
      }}
      title={`${title} · bấm để xem`}
      aria-label={`Xem bằng chứng ${id}`}
      className={cn(
        CHIP,
        "cursor-pointer bg-primary/10 text-primary transition-colors outline-none hover:bg-primary/20 focus-visible:ring-2 focus-visible:ring-ring",
      )}
    >
      {id}
    </button>
  );
}

export function EvidenceRefs({
  ids,
  missing,
  missingTitle,
  empty = null,
  className,
}: {
  ids: string[];
  missing?: "strike" | "muted";
  missingTitle?: string;
  empty?: ReactNode;
  className?: string;
}) {
  if (!ids.length) return <>{empty}</>;
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1 align-middle", className)}>
      {ids.map((id) => (
        <EvidenceRef key={id} id={id} missing={missing} missingTitle={missingTitle} />
      ))}
    </span>
  );
}

/**
 * Chữ tự do của LLM (summary, lý do): `[m-6]` / `[m-6, l-1]` thành chip, phần còn lại giữ nguyên.
 * `unverified`: cách hiện id không có trong sổ. "strike" (mặc định, Verifier, trace) gạch ngang ngay trong câu;
 * "separate" (đoạn giải thích chính, G7-01) bỏ id đó khỏi câu và gom về một dòng chữ nhạt ngay bên dưới.
 */
export function EvidenceText({ text, unverified = "strike" }: { text: string; unverified?: "strike" | "separate" }) {
  const nav = useContext(EvidenceNavContext);
  const split =
    unverified === "separate" ? partitionEvidenceText(text, nav?.rca) : { parts: splitEvidenceText(text), unverified: [] };
  return (
    <>
      {split.parts.map((part, i) =>
        "text" in part ? (
          <span key={i}>{part.text}</span>
        ) : (
          <EvidenceRefs key={i} ids={part.ids} />
        ),
      )}
      {split.unverified.length ? (
        <span className="mt-1.5 flex items-center gap-0.5 text-xs text-muted-foreground/80">
          <span>
            Tham chiếu chưa xác minh: <span className="font-mono">{split.unverified.join(", ")}</span>
          </span>
          <InfoHint title="Tham chiếu chưa xác minh" className="size-5 [&_svg]:size-3.5">
            Agent có nhắc tới các mã này nhưng chúng không có trong sổ bằng chứng đã kiểm, nên không mở được và không
            dùng làm căn cứ. Các mã bấm được trong đoạn trên là bằng chứng đã kiểm.
          </InfoHint>
        </span>
      ) : null}
    </>
  );
}
