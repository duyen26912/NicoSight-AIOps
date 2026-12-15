"use client";

// Tab "Post-mortem" (G5-05, F10): bản tự sinh từ timeline / RCA / đề xuất / audit, SRE sửa 4 phần rồi lưu kèm
// base_revision; Team Lead không sửa. 409 POSTMORTEM_CONFLICT (người khác vừa lưu): tải bản mới nhưng GIỮ chữ đang gõ.
// G6-10: review sau sự cố (postmortem-review.tsx) — Team Lead đóng / trả lại / mở lại; đã đóng thì khoá sửa
// (PUT → 409 POSTMORTEM_CLOSED); 409 REVIEW_CONFLICT (SRE vừa lưu bản mới) → báo + tải lại. Incident đổi (WebSocket /
// poll của màn chi tiết: có lần lưu / review mới) thì tự tải lại bản post-mortem, trừ khi đang sửa.
import {
  CheckCircle2Icon,
  ClipboardCheckIcon,
  CrosshairIcon,
  FileClockIcon,
  HistoryIcon,
  PencilIcon,
  RefreshCwIcon,
  SaveIcon,
  TriangleAlertIcon,
  WrenchIcon,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { DateTime } from "@/components/date-time";
import { ReviewStatusBadge } from "@/components/incident-badges";
import { MarkdownLite } from "@/components/markdown-lite";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { type ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { IncidentDetail, PostMortem, PostMortemMemory, PostMortemSections, ReviewAction } from "@/lib/types";

import { getPostMortem, reviewPostMortem, savePostMortem, toApiError } from "./detail-api";
import {
  INCIDENT_NOT_ENDED,
  editableMemory,
  isIncidentEnded,
  memoryEqual,
  memoryServiceError,
  overLimitKeys,
  POSTMORTEM_CLOSED,
  POSTMORTEM_CONFLICT,
  REVIEW_CONFLICT,
  SECTION_KEYS,
  SECTION_LABEL,
  SECTION_MAX,
  sectionsEqual,
} from "./postmortem";
import { MemoryConfirmation, MemoryEditor } from "./postmortem-memory";
import { ReviewBox } from "./postmortem-review";

const NOT_ENDED_TEXT = "Chưa có post-mortem: incident chưa kết thúc.";

const SECTION_ICON: Record<(typeof SECTION_KEYS)[number], LucideIcon> = {
  timeline: HistoryIcon,
  root_cause: CrosshairIcon,
  remediation: WrenchIcon,
  outcome: CheckCircle2Icon,
};

/** Nhãn Bản nháp / Đã lưu + review (Đã ghi / Cần sửa / Đã duyệt) + người sửa cuối + giờ lưu. */
function StatusLine({ pm }: { pm: PostMortem }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
      <Badge variant={pm.status === "saved" ? "secondary" : "outline"}>{pm.status === "saved" ? "Đã lưu" : "Bản nháp"}</Badge>
      {pm.review_status !== "pending" && pm.review_status !== "not_required" ? <ReviewStatusBadge status={pm.review_status} /> : null}
      {pm.status === "saved" && pm.saved_by ? (
        <span>
          Sửa lần cuối bởi <span className="font-medium text-foreground">{pm.saved_by}</span>
          {pm.saved_at ? (
            <>
              , <DateTime iso={pm.saved_at} />
            </>
          ) : (
            ""
          )}
        </span>
      ) : (
        <span>
          Tự sinh lúc <DateTime iso={pm.generated_at} />, chưa ai lưu
        </span>
      )}
      <span className="tabular-nums">Phiên bản {pm.revision}</span>
    </div>
  );
}

function ReadView({ pm }: { pm: PostMortem }) {
  return (
    <div className="space-y-5">
      <MemoryConfirmation memory={pm.memory} draft={pm.status === "draft"} />
      {SECTION_KEYS.map((k) => {
        const Icon = SECTION_ICON[k];
        return (
          <section key={k} aria-label={SECTION_LABEL[k]} className="space-y-2.5">
            <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
              <Icon className="size-4 shrink-0 text-primary" aria-hidden />
              {SECTION_LABEL[k]}
            </h3>
            {pm.sections[k].trim() ? (
              <div className="rounded-lg border bg-card p-3.5">
                <MarkdownLite untrusted source={pm.sections[k]} />
              </div>
            ) : (
              <p className="rounded-lg border border-dashed p-3 text-xs text-muted-foreground">Chưa có nội dung.</p>
            )}
          </section>
        );
      })}
    </div>
  );
}

function EditView({
  values,
  onChange,
  disabled,
}: {
  values: PostMortemSections;
  onChange: (key: (typeof SECTION_KEYS)[number], value: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="space-y-4">
      {SECTION_KEYS.map((k) => {
        const over = values[k].length > SECTION_MAX;
        const Icon = SECTION_ICON[k];
        return (
          <div key={k} className="space-y-1.5">
            <label htmlFor={`pm-${k}`} className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
              <Icon className="size-4 shrink-0 text-primary" aria-hidden />
              {SECTION_LABEL[k]}
            </label>
            <Textarea
              id={`pm-${k}`}
              value={values[k]}
              onChange={(e) => onChange(k, e.target.value)}
              disabled={disabled}
              aria-invalid={over}
              className="min-h-32 font-mono text-xs leading-5 md:text-xs"
            />
            <p className={over ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
              {values[k].length.toLocaleString("vi-VN")} / {SECTION_MAX.toLocaleString("vi-VN")} ký tự, Markdown
            </p>
          </div>
        );
      })}
    </div>
  );
}

/** Dấu hiệu post-mortem vừa đổi ở phía server: review_status + số mốc lưu / review trên timeline của incident. */
function postMortemVersion(incident: IncidentDetail): string {
  const n = incident.timeline.filter((e) => e.kind === "postmortem_saved" || e.kind.startsWith("review_")).length;
  return `${incident.review_status ?? "-"}|${n}`;
}

export function PostMortemPanel({ incident, onRefresh }: { incident: IncidentDetail; onRefresh?: () => void }) {
  const { user } = useAuth();
  const isSre = user?.role === "sre";
  const ended = isIncidentEnded(incident.status);
  const version = postMortemVersion(incident);

  const [pm, setPm] = useState<PostMortem | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(ended);
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState<PostMortemSections | null>(null);
  const [memory, setMemory] = useState<PostMortemMemory | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  /** Bản mới do người khác lưu, hiện bên cạnh chữ của bạn sau khi gặp 409. */
  const [conflict, setConflict] = useState<PostMortem | null>(null);
  /** G6-10: thông báo sau 409 REVIEW_CONFLICT (đã tải lại bản mới nhất). */
  const [reviewNotice, setReviewNotice] = useState<string | null>(null);
  // Đang sửa thì không tự tải lại: lần Lưu phải dùng đúng revision đang sửa để backend báo 409 nếu ai đó vừa lưu.
  const editingRef = useRef(false);
  useEffect(() => {
    editingRef.current = editing;
  }, [editing]);

  const load = useCallback(async () => {
    try {
      setPm(await getPostMortem(incident.id));
      setError(null);
    } catch (e) {
      setError(toApiError(e));
    } finally {
      setLoading(false);
    }
  }, [incident.id]);

  const reload = () => {
    setLoading(true);
    void load();
  };

  useEffect(() => {
    if (!ended) return;
    // trong callback hẹn giờ: tránh setState đồng bộ trong effect. `version` đổi (có lần lưu / review mới) → tải lại.
    const t = setTimeout(() => {
      if (!editingRef.current) void load();
    }, 0);
    return () => clearTimeout(t);
  }, [ended, load, version]);

  if (!ended || error?.code === INCIDENT_NOT_ENDED) {
    return (
      <EmptyState icon={FileClockIcon} className="px-4">
        {NOT_ENDED_TEXT}
      </EmptyState>
    );
  }

  if (!pm) {
    if (loading) {
      return (
        <div className="space-y-3 p-4" aria-busy>
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      );
    }
    return (
      <EmptyState
        icon={TriangleAlertIcon}
        className="px-4"
        action={
          <Button variant="outline" size="sm" onClick={() => reload()}>
            <RefreshCwIcon aria-hidden />
            Thử lại
          </Button>
        }
      >
        {error?.status === 403 ? "Bạn không có quyền xem post-mortem." : `Không tải được post-mortem: ${error?.message ?? "lỗi không xác định"}`}
      </EmptyState>
    );
  }

  const closed = pm.review_status === "closed";
  const canEdit = isSre && !closed;

  const startEdit = () => {
    setReviewNotice(null);
    setValues({ ...pm.sections });
    setMemory(editableMemory(pm));
    setSaveError(null);
    setConflict(null);
    setEditing(true);
  };
  const cancelEdit = () => {
    setEditing(false);
    setValues(null);
    setMemory(null);
    setSaveError(null);
    setConflict(null);
  };

  const normalizedMemory = memory ? { ...memory, service: memory.service?.trim() || null } : null;
  const memoryChanged = normalizedMemory !== null && !memoryEqual(normalizedMemory, editableMemory(pm));
  const dirty = editing && values !== null && (pm.status === "draft" || !sectionsEqual(values, pm.sections) || memoryChanged);
  const tooLong = values ? overLimitKeys(values).length > 0 : false;
  const canSave = dirty && !closed && !tooLong && !!normalizedMemory && !memoryServiceError(normalizedMemory);

  const save = async () => {
    if (!values || !canSave || saving) return;
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await savePostMortem(incident.id, {
        sections: values,
        base_revision: pm.revision,
        memory: pm.status === "draft" || memoryChanged ? normalizedMemory : pm.memory,
      });
      setPm(saved);
      setEditing(false);
      setValues(null);
      setMemory(null);
      setConflict(null);
      onRefresh?.(); // review_status, tiến trình, timeline của incident đổi theo
    } catch (e) {
      const err = toApiError(e);
      if (err.code === POSTMORTEM_CONFLICT) {
        // Tải bản mới nhưng không đụng tới `values`: chữ đang gõ còn nguyên để chép sang; lần Lưu sau dùng revision mới.
        try {
          const latest = await getPostMortem(incident.id);
          setPm(latest);
          setConflict(latest);
        } catch (e2) {
          setSaveError(toApiError(e2).message);
        }
      } else if (err.code === POSTMORTEM_CLOSED) {
        // Team Lead vừa đóng review: tải bản mới (khoá), giữ chữ đang gõ để chép ra nếu cần.
        setSaveError("Team Lead vừa đóng review nên post-mortem đã khoá, bản của bạn chưa được lưu. Cần Team Lead mở lại mới sửa được.");
        try {
          setPm(await getPostMortem(incident.id));
        } catch {
          // giữ thông báo trên; bấm Tải lại sau
        }
      } else if (err.code === "KNOWLEDGE_LEAK") {
        setSaveError("Nội dung nhắc tới dữ liệu đánh giá. Hãy sửa nội dung hoặc bỏ chọn dùng làm kinh nghiệm rồi lưu lại.");
      } else {
        setSaveError(err.message);
      }
    } finally {
      setSaving(false);
    }
  };

  const submitReview = async (action: ReviewAction, reason: string | null, revision: number): Promise<string | null> => {
    try {
      setPm(await reviewPostMortem(incident.id, { action, revision, reason }));
      setReviewNotice(null);
      onRefresh?.();
      return null;
    } catch (e) {
      const err = toApiError(e);
      if (err.code !== REVIEW_CONFLICT) return err.message;
      // SRE vừa lưu bản mới: không review mù trên bản cũ — tải lại, đóng hộp thoại, báo để Team Lead đọc lại.
      try {
        const latest = await getPostMortem(incident.id);
        setPm(latest);
        setReviewNotice(
          `${latest.saved_by ?? "SRE"} vừa lưu phiên bản ${latest.revision} trong lúc bạn xem. Đã tải bản mới nhất, hãy đọc lại rồi review.`,
        );
      } catch (e2) {
        return toApiError(e2).message;
      }
      onRefresh?.();
      return null;
    }
  };

  return (
    <div className="space-y-5 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
            <ClipboardCheckIcon className="size-4 shrink-0 text-primary" aria-hidden />
            Báo cáo sau sự cố
          </h3>
          <StatusLine pm={pm} />
          {!isSre ? (
            <p className="text-xs text-muted-foreground">
              Chỉ SRE được sửa nội dung; Team Lead duyệt, trả lại, mở lại hoặc đóng không cần post-mortem.
            </p>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {editing ? (
            <>
              <Button variant="outline" size="sm" onClick={cancelEdit} disabled={saving}>
                Hủy
              </Button>
              <Button size="sm" onClick={() => void save()} disabled={saving || !canSave}>
                <SaveIcon aria-hidden />
                {saving ? "Đang lưu..." : "Lưu"}
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" size="sm" onClick={() => reload()} disabled={loading}>
                <RefreshCwIcon className={loading ? "animate-spin" : undefined} aria-hidden />
                Tải lại
              </Button>
              {canEdit ? (
                <Button size="sm" onClick={startEdit}>
                  <PencilIcon aria-hidden />
                  Sửa
                </Button>
              ) : null}
            </>
          )}
        </div>
      </div>

      {reviewNotice ? (
        <p role="alert" className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-foreground">
          {reviewNotice}
        </p>
      ) : null}

      <ReviewBox pm={pm} role={user?.role} disabled={loading || editing} onSubmit={submitReview} />

      {saveError ? (
        <p role="alert" className="rounded-lg border border-critical/30 bg-critical/10 px-3 py-2 text-sm text-critical">
          {saveError}
        </p>
      ) : null}

      {conflict ? (
        <div role="alert" className="space-y-1 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-foreground">
          <p className="font-medium">
            {conflict.saved_by ?? "Người khác"} vừa lưu phiên bản {conflict.revision}. Đã tải bản mới.
          </p>
          <p>
            Nội dung và xác nhận bạn đang sửa vẫn được giữ. Bấm Lưu sẽ tạo phiên bản từ các giá trị này, hãy so sánh trước (bản mới
            nhất nằm ở phần &ldquo;Bản mới nhất&rdquo; dưới cùng).
          </p>
        </div>
      ) : null}

      {editing && values && memory ? (
        <>
          <MemoryEditor memory={memory} onChange={setMemory} disabled={saving} />
          <EditView values={values} onChange={(k, v) => setValues({ ...values, [k]: v })} disabled={saving} />
        </>
      ) : (
        <ReadView pm={pm} />
      )}

      {editing && conflict ? (
        <details open className="rounded-lg border bg-muted/30 p-3">
          <summary className="cursor-pointer text-sm font-semibold">Bản mới nhất (phiên bản {conflict.revision})</summary>
          <div className="mt-3">
            <ReadView pm={conflict} />
          </div>
        </details>
      ) : null}
    </div>
  );
}
