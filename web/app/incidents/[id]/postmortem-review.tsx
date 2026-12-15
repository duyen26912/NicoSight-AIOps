"use client";

// Khối review sau sự cố trong tab Post-mortem (G6-10, backend G6-9). Hiện cho mọi người: đang ở bước nào của review,
// lý do trả lại / mở lại gần nhất, ai đóng lúc nào. Team Lead có nút Đóng (gửi đúng revision đang xem), Trả lại / Mở lại
// (hộp thoại bắt buộc lý do). Backend vẫn là nơi kiểm luật (vai trò, trạng thái, revision); nút ở đây chỉ ẩn / khoá cho đúng.
// PRD v2.39: incident không cần post-mortem (luật mặc định) hiện lý do; Team Lead "Đóng, không cần post-mortem" khi chưa có
// bản nào (kể cả incident luật bắt buộc) hoặc "Yêu cầu post-mortem" cho incident không bắt buộc; cả hai bắt buộc lý do.
import { FileMinusIcon, FilePenLineIcon, LoaderCircleIcon, LockIcon, LockOpenIcon, Undo2Icon, type LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { formatDateTime } from "@/components/incident-display";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogMedia,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { PostMortem, ReviewAction, Role } from "@/lib/types";
import { cn } from "@/lib/utils";

import { lastReview, POSTMORTEM_MIN_MINUTES, REVIEW_ACTION_LABEL, REVIEW_REASON_MAX, reviewButtons, reviewReasonError } from "./postmortem";

/**
 * Gửi review; trả thông báo lỗi để hiện trong hộp thoại, null khi xong (kể cả 409 đã được panel xử lý). `revision` là
 * revision lúc mở hộp thoại: bản tự tải lại trong lúc hộp thoại mở thì backend trả 409 REVIEW_CONFLICT, không review mù.
 */
export type SubmitReview = (action: ReviewAction, reason: string | null, revision: number) => Promise<string | null>;

const DIALOG: Record<ReviewAction, { title: string; description: string; icon: LucideIcon; media: string; confirm: string }> = {
  close: {
    title: "Duyệt và đóng post-mortem?",
    description: "Post-mortem sẽ bị khoá, SRE không sửa được nữa cho tới khi Team Lead mở lại.",
    icon: LockIcon,
    media: "bg-success/10 text-success",
    confirm: "Duyệt & đóng",
  },
  return: {
    title: "Trả lại post-mortem cho SRE?",
    description: "SRE thấy lý do của bạn, sửa và lưu lại thì post-mortem quay về chờ review.",
    icon: Undo2Icon,
    media: "bg-warning/10 text-warning",
    confirm: "Trả lại",
  },
  reopen: {
    title: "Mở lại review?",
    description: "Post-mortem hết khoá, SRE sửa và lưu được; review quay về chờ Team Lead.",
    icon: LockOpenIcon,
    media: "bg-info/10 text-info",
    confirm: "Mở lại",
  },
  waive: {
    title: "Đóng incident, không cần post-mortem?",
    description: "Incident không còn trong danh sách cần post-mortem. SRE vẫn viết được nếu muốn; bạn có thể yêu cầu lại sau.",
    icon: FileMinusIcon,
    media: "bg-muted text-muted-foreground",
    confirm: "Đóng, không cần post-mortem",
  },
  require: {
    title: "Yêu cầu SRE viết post-mortem?",
    description: "Incident chuyển sang cần post-mortem; SRE thấy lý do của bạn.",
    icon: FilePenLineIcon,
    media: "bg-warning/10 text-warning",
    confirm: "Yêu cầu post-mortem",
  },
};

const PLACEHOLDER: Partial<Record<ReviewAction, string>> = {
  return: "Vd. thiếu mốc thời gian rollback, bổ sung số liệu error rate sau khi xử lý",
  waive: "Vd. alert tự hết sau vài phút, không ảnh hưởng người dùng; do chaos test",
  require: "Vd. lỗi lặp lại lần thứ 3 trong tuần, cần ghi nguyên nhân và cách phòng",
};

function ReviewDialog({
  action,
  revision,
  onClose,
  onSubmit,
}: {
  action: ReviewAction;
  revision: number;
  onClose: () => void;
  onSubmit: SubmitReview;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const required = action !== "close";
  const reasonError = required || reason.trim() ? reviewReasonError(reason) : null;
  const d = DIALOG[action];
  const Icon = d.icon;

  const submit = async () => {
    if (busy || reasonError) return;
    setBusy(true);
    setError(null);
    const err = await onSubmit(action, reason.trim() || null, revision);
    setBusy(false);
    if (err) setError(err);
    else onClose();
  };

  return (
    <AlertDialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <AlertDialogContent className="data-[size=default]:sm:max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <AlertDialogHeader>
            <AlertDialogMedia className={d.media}>
              <Icon />
            </AlertDialogMedia>
            <AlertDialogTitle>{d.title}</AlertDialogTitle>
            <AlertDialogDescription>
              {d.description}
              {revision > 0 ? ` Bạn đang xem phiên bản ${revision}.` : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="review-reason">
              {required ? (
                <>
                  Lý do <span className="text-destructive">*</span>
                </>
              ) : (
                "Ghi chú (không bắt buộc)"
              )}
            </Label>
            <Textarea
              id="review-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required={required}
              maxLength={REVIEW_REASON_MAX}
              rows={3}
              autoFocus
              aria-invalid={!!reasonError && reason.length > 0}
              placeholder={PLACEHOLDER[action]}
            />
            <p className="flex justify-between gap-3 text-xs text-muted-foreground">
              <span>{required ? `Bắt buộc, tối đa ${REVIEW_REASON_MAX.toLocaleString("vi-VN")} ký tự.` : "Ghi vào lịch sử review và dòng thời gian."}</span>
              <span className="shrink-0 tabular-nums">
                {reason.length}/{REVIEW_REASON_MAX}
              </span>
            </p>
          </div>
          {error ? (
            <p role="alert" className="rounded-lg border border-critical/30 bg-critical/10 px-3 py-2 text-sm text-critical">
              {error}
            </p>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel type="button" disabled={busy}>
              Thôi
            </AlertDialogCancel>
            <Button type="submit" disabled={busy || !!reasonError}>
              {busy ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
              {d.confirm}
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** Thứ tự nút: thao tác chính trước. */
const BUTTON_ORDER: ReviewAction[] = ["close", "return", "reopen", "waive", "require"];

function Note({
  tone,
  actions,
  children,
}: {
  tone: "info" | "warning" | "success" | "neutral";
  actions?: ReactNode;
  children: ReactNode;
}) {
  const cls = {
    info: "border-info/30 bg-info/5",
    warning: "border-warning/40 bg-warning/10",
    success: "border-success/30 bg-success/5",
    neutral: "border-border bg-muted/40",
  }[tone];
  return (
    <div className={cn("flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3 text-sm", cls)}>
      <div className="min-w-0 flex-1 space-y-1">{children}</div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

/** Lý do kèm theo một lần review (chữ người dùng nhập: hiện nguyên văn, giữ xuống dòng). */
function Reason({ text }: { text: string | null }) {
  if (!text) return null;
  return <p className="whitespace-pre-line wrap-break-word text-foreground">{text}</p>;
}

/** Tình trạng review + nút của Team Lead. Không hiện gì khi incident chưa kết thúc / backend không gửi review_status. */
export function ReviewBox({
  pm,
  role,
  disabled,
  onSubmit,
}: {
  pm: PostMortem;
  role: Role | null | undefined;
  /** Đang lưu / tải: khoá nút để không gửi review trên bản sắp đổi. */
  disabled?: boolean;
  onSubmit: SubmitReview;
}) {
  const [dialog, setDialog] = useState<{ action: ReviewAction; revision: number } | null>(null);
  const status = pm.review_status;
  if (!status || status === "not_ended") return null;
  const buttons = reviewButtons(pm, role);
  const last = lastReview(pm);
  const lead = role === "lead";

  const shown = BUTTON_ORDER.filter((a) => buttons[a]);
  const actionButtons = shown.length ? (
    <>
      {shown.map((action, i) => {
        const Icon = DIALOG[action].icon;
        return (
          <Button
            key={action}
            variant={i === 0 && action !== "waive" ? "default" : "outline"}
            size="sm"
            className={i === 0 && action !== "waive" ? undefined : "bg-card"}
            onClick={() => setDialog({ action, revision: pm.revision })}
            disabled={disabled}
          >
            <Icon aria-hidden />
            {REVIEW_ACTION_LABEL[action]}
          </Button>
        );
      })}
    </>
  ) : null;

  let body: ReactNode;
  if (status === "pending") {
    const required = last?.action === "require" ? last : null;
    body = (
      <Note tone="warning" actions={actionButtons}>
        <p>
          <span className="font-semibold text-foreground">Cần post-mortem:</span>{" "}
          {required ? `${required.actor} yêu cầu lúc ${formatDateTime(required.at)}.` : pm.required_reason ? `${pm.required_reason}.` : null}
        </p>
        {required ? <Reason text={required.reason} /> : null}
        <p className="text-xs text-muted-foreground">
          {lead ? "SRE chưa lưu bản nào. Bạn có thể đóng sớm nếu không cần post-mortem." : "Lưu post-mortem để gửi Team Lead review."}
        </p>
      </Note>
    );
  } else if (status === "not_required") {
    const waived = last?.action === "waive" ? last : null;
    body = (
      <Note tone="neutral" actions={actionButtons}>
        <p className="flex items-center gap-1.5 font-semibold text-foreground">
          <FileMinusIcon className="size-3.5" aria-hidden />
          {waived ? `${waived.actor} đóng, không cần post-mortem lúc ${formatDateTime(waived.at)}` : "Không cần post-mortem"}
        </p>
        {waived ? (
          <Reason text={waived.reason} />
        ) : (
          <p className="text-xs text-muted-foreground">
            Incident tự hết, không có đề xuất gửi duyệt (HITL), không phải SEV0 / SEV1 kéo dài từ {POSTMORTEM_MIN_MINUTES} phút.
          </p>
        )}
        <p className="text-xs text-muted-foreground">SRE vẫn có thể viết và lưu post-mortem nếu thấy cần.</p>
      </Note>
    );
  } else if (status === "changes_requested") {
    const returned = lastReview(pm, "return");
    body = (
      <Note tone="warning" actions={actionButtons}>
        <p className="font-semibold text-warning">
          {returned ? `${returned.actor} trả lại lúc ${formatDateTime(returned.at)} (phiên bản ${returned.revision})` : "Team Lead đã trả lại"}
        </p>
        <Reason text={returned?.reason ?? null} />
        <p className="text-xs text-muted-foreground">{lead ? "Chờ SRE sửa và lưu lại." : "Sửa theo góp ý rồi lưu để gửi review lần nữa."}</p>
      </Note>
    );
  } else if (status === "closed") {
    const closed = lastReview(pm, "close");
    body = (
      <Note tone="success" actions={actionButtons}>
        <p className="flex items-center gap-1.5 font-semibold text-success">
          <LockIcon className="size-3.5" aria-hidden />
          {closed ? `Đã duyệt & đóng bởi ${closed.actor} lúc ${formatDateTime(closed.at)} (phiên bản ${closed.revision})` : "Post-mortem đã duyệt"}
        </p>
        <Reason text={closed?.reason ?? null} />
        <p className="text-xs text-muted-foreground">Post-mortem đã khoá; muốn sửa thì Team Lead mở lại.</p>
      </Note>
    );
  } else {
    // in_review: lần đầu, sau khi SRE sửa bản bị trả lại, hoặc sau khi Team Lead mở lại.
    body = (
      <Note tone="info" actions={actionButtons}>
        <p>
          <span className="font-semibold text-foreground">Chờ Team Lead review</span> phiên bản {pm.revision}
          {pm.saved_by ? ` (${pm.saved_by} lưu${pm.saved_at ? ` lúc ${formatDateTime(pm.saved_at)}` : ""})` : ""}.
        </p>
        {last?.action === "reopen" ? (
          <>
            <p className="text-xs text-muted-foreground">
              {last.actor} mở lại lúc {formatDateTime(last.at)}:
            </p>
            <Reason text={last.reason} />
          </>
        ) : last?.action === "return" ? (
          <p className="text-xs text-muted-foreground">
            Lần trả lại trước ({last.actor}, phiên bản {last.revision}): {last.reason}
          </p>
        ) : null}
      </Note>
    );
  }

  return (
    <section aria-label="Review sau sự cố">
      {body}
      {dialog ? (
        <ReviewDialog key={dialog.action} action={dialog.action} revision={dialog.revision} onClose={() => setDialog(null)} onSubmit={onSubmit} />
      ) : null}
    </section>
  );
}
