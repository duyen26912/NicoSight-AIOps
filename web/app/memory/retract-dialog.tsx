"use client";

// Hộp thoại Team Lead thu hồi một lý do reject (G4-15). Lý do thu hồi bắt buộc (3–1000 ký tự, như RetractRequest).
// Nói rõ: bản ghi không bị xoá, chỉ đánh dấu thu hồi, agent không dùng nữa. Lỗi backend (403 / 409 / 422) hiện ngay
// trong hộp thoại; 409 ALREADY_RETRACTED → tải lại trang để thấy trạng thái mới.
import { ArchiveXIcon, InfoIcon, LoaderCircleIcon } from "lucide-react";
import { useState } from "react";

import { describeAction } from "@/components/incident-display";
import { errorCode, errorMessage } from "@/components/states/error-state";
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
import type { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { MAX_RETRACT_REASON, MIN_RETRACT_REASON, retractRejection } from "@/lib/knowledge-api";
import type { ProposalAction, RejectionMemoryItem } from "@/lib/types";

import { toApiError } from "../incidents/[id]/detail-api";

/** "rollout restart deployment/paymentservice"; hành động lạ (ngoài allowlist hiện tại) thì ghép thô. */
export function rejectionActionText(r: Pick<RejectionMemoryItem, "action" | "target" | "replicas">): string {
  if (!r.action) return r.target ?? "—";
  if (r.action === "rollout_restart" || r.action === "scale" || r.action === "delete_pod" || r.action === "rollout_undo") {
    return describeAction({ action: r.action as ProposalAction, target: r.target ?? "?", replicas: r.replicas });
  }
  return `${r.action} ${r.target ?? ""}`.trim();
}

export function RetractDialog({
  item,
  onOpenChange,
  onRetracted,
  onConflict,
}: {
  item: RejectionMemoryItem | null;
  onOpenChange: (open: boolean) => void;
  onRetracted: (item: RejectionMemoryItem) => void;
  /** Bản ghi đã bị thu hồi ở nơi khác (409): tải lại dữ liệu. */
  onConflict: () => void;
}) {
  return (
    <AlertDialog open={item !== null} onOpenChange={onOpenChange}>
      <AlertDialogContent className="data-[size=default]:sm:max-w-lg">
        {item ? (
          <RetractForm key={item.id} item={item} onCancel={() => onOpenChange(false)} onRetracted={onRetracted} onConflict={onConflict} />
        ) : null}
      </AlertDialogContent>
    </AlertDialog>
  );
}

function RetractForm({
  item,
  onCancel,
  onRetracted,
  onConflict,
}: {
  item: RejectionMemoryItem;
  onCancel: () => void;
  onRetracted: (item: RejectionMemoryItem) => void;
  onConflict: () => void;
}) {
  const { user } = useAuth();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const reasonOk = reason.trim().length >= MIN_RETRACT_REASON;

  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!reasonOk || busy) return;
        setBusy(true);
        setError(null);
        retractRejection(item.id, reason, user)
          .then((updated) => {
            onRetracted(updated);
            onCancel();
          })
          .catch((err) => {
            const apiErr = toApiError(err);
            setError(apiErr);
            if (apiErr.status === 409) onConflict();
          })
          .finally(() => setBusy(false));
      }}
    >
      <AlertDialogHeader>
        <AlertDialogMedia className="bg-destructive/10 text-destructive">
          <ArchiveXIcon />
        </AlertDialogMedia>
        <AlertDialogTitle>Thu hồi lý do bị từ chối?</AlertDialogTitle>
        <AlertDialogDescription>
          Lý do Team Lead đã ghi khi từ chối <span className="font-mono">{rejectionActionText(item)}</span>
          {item.incident_id ? (
            <>
              {" "}
              ở incident <span className="font-mono">{item.incident_id}</span>
            </>
          ) : null}
          .
        </AlertDialogDescription>
      </AlertDialogHeader>

      <blockquote className="rounded-lg border bg-muted/40 px-3 py-2 text-sm text-foreground">{item.reason}</blockquote>

      <div className="flex items-start gap-2 rounded-lg border border-info/30 bg-info/10 px-3 py-2 text-sm text-info">
        <InfoIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>
          Bản ghi <strong className="font-semibold">không bị xoá</strong>, chỉ đánh dấu đã thu hồi. Từ lần chẩn đoán sau,
          agent sẽ không dùng lý do này nữa. Thao tác được ghi vào audit log.
        </span>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`retract-${item.id}`}>
          Lý do thu hồi <span className="text-destructive">*</span>
        </Label>
        <Textarea
          id={`retract-${item.id}`}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          required
          minLength={MIN_RETRACT_REASON}
          maxLength={MAX_RETRACT_REASON}
          rows={3}
          autoFocus
          placeholder="Vd. đã tăng memory limit, restart giờ đã an toàn"
        />
        <p className="flex justify-between gap-3 text-xs text-muted-foreground">
          <span>
            Bắt buộc, {MIN_RETRACT_REASON}–{MAX_RETRACT_REASON} ký tự.
          </span>
          <span className="shrink-0 tabular-nums">
            {reason.length}/{MAX_RETRACT_REASON}
          </span>
        </p>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {errorMessage(error)} <span className="font-mono text-xs">({errorCode(error)})</span>
        </p>
      ) : null}

      <AlertDialogFooter>
        <AlertDialogCancel type="button" disabled={busy}>
          Thôi
        </AlertDialogCancel>
        <Button type="submit" variant="destructive" disabled={!reasonOk || busy}>
          {busy ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
          Xác nhận thu hồi
        </Button>
      </AlertDialogFooter>
    </form>
  );
}
