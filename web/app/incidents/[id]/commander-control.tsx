"use client";

// Incident Commander (G5-21) trên header trang chi tiết: ai đang là IC, nút "Nhận xử lý" (SRE, khi chưa có IC) và
// "Chuyển IC" / "Giao IC" (IC hiện tại / Team Lead, hộp thoại chọn SRE + lý do bắt buộc). Gọi
// POST /incidents/{id}/commander; backend kiểm luật và ghi audit (kể cả lần bị chặn) — UI chỉ ẩn nút không áp dụng.
import { ArrowRightLeftIcon, HandIcon, LoaderCircleIcon, UserRoundCheckIcon, UserRoundMinusIcon, UserRoundXIcon } from "lucide-react";
import { useState } from "react";

import { dateTimeTitle } from "@/components/incident-display";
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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Incident, IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { commanderOpen, commanderView } from "./commander";
import { setCommander, toApiError } from "./detail-api";
import { ActionError } from "./proposal-panel";

const MIN_REASON = 3;

/** "IC: sre1" hoặc nhãn cảnh báo "Chưa nhận". Dùng cả ở card Thông tin incident. */
export function CommanderName({
  incident,
  className,
}: {
  incident: Pick<Incident, "commander" | "commander_since" | "status">;
  className?: string;
}) {
  // v2.41: incident đã xử lý xong mà chưa ai nhận = tự hết, không ai phải làm gì → không cảnh báo.
  if (!incident.commander && !commanderOpen(incident)) {
    return (
      <span
        className={cn("inline-flex items-center gap-1 text-muted-foreground", className)}
        title="Incident đã xử lý xong trước khi có người nhận; không cần IC"
      >
        <UserRoundMinusIcon className="size-4" aria-hidden />
        Không cần
      </span>
    );
  }
  if (!incident.commander) {
    return (
      <span className={cn("inline-flex items-center gap-1 font-medium text-warning", className)} title="Chưa có ai nhận xử lý incident này">
        <UserRoundXIcon className="size-4" aria-hidden />
        Chưa nhận
      </span>
    );
  }
  return (
    <span
      className={cn("inline-flex items-center gap-1", className)}
      title={incident.commander_since ? `Từ ${dateTimeTitle(incident.commander_since)}` : undefined}
    >
      <UserRoundCheckIcon className="size-4 text-primary" aria-hidden />
      <span className="font-mono font-medium">{incident.commander}</span>
    </span>
  );
}

export function CommanderControl({ incident, onChanged }: { incident: IncidentDetail; onChanged: () => void }) {
  const { user } = useAuth();
  const view = commanderView(incident, user);
  const [busy, setBusy] = useState<"claim" | "transfer" | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [open, setOpen] = useState(false);

  const run = async (kind: "claim" | "transfer", fn: () => Promise<unknown>): Promise<boolean> => {
    setBusy(kind);
    setError(null);
    try {
      await fn();
      onChanged();
      return true;
    } catch (e) {
      setError(toApiError(e));
      return false;
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {/* G5-36: nhãn ngắn "IC" (header gọn); rê chuột / trình đọc màn hình có tên đầy đủ. Đóng khung cùng cỡ nút Làm mới
          bên cạnh để cụm đầu trang đều nhau; nút Nhận xử lý / Chuyển IC nằm ngoài khung. */}
      <span className="inline-flex h-10 items-center gap-1.5 whitespace-nowrap rounded-lg border border-border bg-card px-3 dark:border-input">
        <abbr title="Incident Commander" aria-label="Incident Commander" className="text-muted-foreground no-underline">
          IC:
        </abbr>
        <CommanderName incident={incident} />
        {view.isMe ? <span className="text-xs text-muted-foreground">(bạn)</span> : null}
      </span>
      {view.canClaim ? (
        <Button size="lg" disabled={busy !== null} onClick={() => void run("claim", () => setCommander(incident.id, { action: "claim" }))}>
          {busy === "claim" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <HandIcon aria-hidden />}
          Nhận xử lý
        </Button>
      ) : null}
      {view.canTransfer ? (
        <Button size="lg" variant="outline" className="bg-card" disabled={busy !== null} onClick={() => setOpen(true)}>
          <ArrowRightLeftIcon aria-hidden />
          {incident.commander ? (view.isMe ? "Chuyển IC" : "Gán lại IC") : "Giao IC"}
        </Button>
      ) : null}
      {error && !open ? <ActionError error={error} onDismiss={() => setError(null)} className="basis-full" /> : null}
      <TransferDialog
        incident={incident}
        targets={view.targets}
        open={open}
        onOpenChange={(v) => {
          setOpen(v);
          if (!v) setError(null);
        }}
        busy={busy === "transfer"}
        error={open ? error : null}
        onSubmit={(to, reason) =>
          run("transfer", () => setCommander(incident.id, { action: "transfer", to, reason })).then((ok) => ok && setOpen(false))
        }
      />
    </div>
  );
}

function TransferDialog({
  incident,
  targets,
  open,
  onOpenChange,
  busy,
  error,
  onSubmit,
}: {
  incident: IncidentDetail;
  targets: string[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  busy: boolean;
  error: ApiError | null;
  onSubmit: (to: string, reason: string) => void;
}) {
  const [to, setTo] = useState<string>(targets[0] ?? "");
  const [reason, setReason] = useState("");
  const target = targets.includes(to) ? to : (targets[0] ?? "");
  const ok = !!target && reason.trim().length >= MIN_REASON;
  const items = Object.fromEntries(targets.map((t) => [t, t]));
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="data-[size=default]:sm:max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (ok) onSubmit(target, reason.trim());
          }}
        >
          <AlertDialogHeader>
            <AlertDialogMedia className="bg-primary/10 text-primary">
              <ArrowRightLeftIcon />
            </AlertDialogMedia>
            <AlertDialogTitle>{incident.commander ? "Chuyển Incident Commander" : "Giao Incident Commander"}</AlertDialogTitle>
            <AlertDialogDescription>
              Người nhận chịu trách nhiệm incident <span className="font-mono">{incident.id}</span> và là người duy nhất được
              gửi duyệt đề xuất. Lần chuyển được ghi vào audit log và dòng thời gian.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor={`ic-to-${incident.id}`}>Giao cho (SRE)</Label>
            <Select value={target} onValueChange={(v) => v && setTo(v as string)} items={items}>
              <SelectTrigger id={`ic-to-${incident.id}`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {targets.map((t) => (
                  <SelectItem key={t} value={t}>
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`ic-reason-${incident.id}`}>
              Lý do <span className="text-destructive">*</span>
            </Label>
            <Textarea
              id={`ic-reason-${incident.id}`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required
              minLength={MIN_REASON}
              maxLength={500}
              rows={3}
              placeholder="Vd. hết ca trực, bàn giao cho sre2"
            />
            <p className="flex justify-between gap-3 text-xs text-muted-foreground">
              <span>Bắt buộc, {MIN_REASON}–500 ký tự.</span>
              <span className="shrink-0 tabular-nums">{reason.length}/500</span>
            </p>
          </div>
          {error ? <ActionError error={error} /> : null}
          <AlertDialogFooter>
            <AlertDialogCancel type="button">Thôi</AlertDialogCancel>
            <Button type="submit" disabled={!ok || busy}>
              {busy ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
              Xác nhận chuyển
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
