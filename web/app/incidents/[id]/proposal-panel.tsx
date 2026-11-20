"use client";

// Khối đề xuất khắc phục (MVP-12, wireframe 2.5 / 2.6): action, target, dry-run, blast radius, rollback; nút Gửi duyệt
// (SRE), Accept / Cancel (Team Lead) gọi API MVP-06; tiến trình thực thi executing → executed / rolled_back / escalated.
//
// Phân quyền nằm ở BACKEND (src/hitl/policy.py). Nút sai vai trò vẫn hiện (kiểu phụ, có ghi chú) và vẫn gọi API để
// backend chặn + ghi audit log — PRD F7: "SRE bấm Approve thì bị chặn và hiện lý do" (bước 3 kịch bản demo).
//
// Bố cục: nút hành động (Gửi duyệt / Accept / Cancel) nằm ở góc trên phải header trang (ProposalActions) — luôn thấy
// được, kể cả trên mobile. Cột phải chỉ còn chi tiết đề xuất (cuộn bên trong) + khu Quyết định / Tiến trình ghim đáy
// card (đếm ngược, requester, ghi chú vai trò, các bước thực thi).
//
// Incident đã xử lý (mọi alert resolved) mà đề xuất còn nháp / hết hạn: không hiện Gửi duyệt nữa (backend cũng trả 409
// INVALID_STATE "Incident đã đóng"), badge đổi thành "Không còn hiệu lực".
import {
  CheckIcon,
  CircleAlertIcon,
  CircleCheckIcon,
  CircleXIcon,
  FilePlusIcon,
  InfoIcon,
  LoaderCircleIcon,
  MinusIcon,
  SendIcon,
  ShieldAlertIcon,
  TimerIcon,
  WrenchIcon,
  XIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { ProposalStatusBadge } from "@/components/incident-badges";
import { ACTION_LABEL, countdown, describeAction, formatDateTime, isActiveProposal } from "@/components/incident-display";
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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError, IncidentDetail, Proposal, ProposalAction, User } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { approveProposal, createProposal, rejectProposal, submitProposal, toApiError } from "./detail-api";
import { SectionTitle } from "./evidence-cards";
import { useLoginRedirect, useNow } from "./hooks";

// Deployment của Online Boutique trong namespace boutique — gợi ý cho ô nhập; backend vẫn kiểm allowlist.
const BOUTIQUE_DEPLOYMENTS = [
  "adservice",
  "cartservice",
  "checkoutservice",
  "currencyservice",
  "emailservice",
  "frontend",
  "paymentservice",
  "productcatalogservice",
  "recommendationservice",
  "redis-cart",
  "shippingservice",
];

const MIN_REASON = 3; // RejectRequest.reason: min_length=3

const ERROR_TITLE: Record<number, string> = {
  401: "Chưa đăng nhập",
  403: "Bị chặn",
  404: "Không tìm thấy",
  409: "Trạng thái không hợp lệ",
  410: "Đề xuất đã hết hạn",
  422: "Thiếu hoặc sai thông tin",
};

export function ActionError({ error, onDismiss, className }: { error: ApiError; onDismiss?: () => void; className?: string }) {
  const title = ERROR_TITLE[error.status] ?? (error.status ? `Lỗi ${error.status}` : "Không kết nối được backend");
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive",
        className,
      )}
    >
      <ShieldAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          {title}
          {error.status ? <span className="ml-1.5 font-mono text-xs font-normal">{error.status} {error.code}</span> : null}
        </p>
        <p className="wrap-break-word">{error.message}</p>
        {error.status === 403 ? <p className="mt-1 text-xs opacity-80">Lần thử này đã được ghi vào audit log.</p> : null}
      </div>
      {onDismiss ? (
        <Button variant="ghost" size="icon-xs" className="-mt-0.5 -mr-1 text-destructive" onClick={onDismiss} aria-label="Đóng thông báo lỗi">
          <XIcon aria-hidden />
        </Button>
      ) : null}
    </div>
  );
}

export type ProposalActionState = ReturnType<typeof useProposalAction>;

/** Đề xuất hiển thị chính: đề xuất đang hoạt động (nháp / chờ duyệt / đang chạy), không có thì cái mới nhất. */
export function mainProposal(incident: IncidentDetail): Proposal | null {
  return incident.proposals.find(isActiveProposal) ?? incident.proposals[0] ?? null;
}

/** Nháp / hết hạn nhưng incident đã xử lý xong → không còn gì để gửi duyệt (backend chặn 409 "Incident đã đóng"). */
function isStaleDraft(p: Proposal, incident: IncidentDetail): boolean {
  return incident.status === "resolved" && (p.status === "draft" || p.status === "expired");
}

/** Gọi một thao tác của MVP-06: giữ trạng thái bận + lỗi; thành công thì đẩy Proposal mới lên trang. */
export function useProposalAction(onChange: (p: Proposal) => void) {
  const toLogin = useLoginRedirect();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(name: string, call: () => Promise<Proposal>): Promise<boolean> {
    setBusy(name);
    setError(null);
    try {
      onChange(await call());
      return true;
    } catch (e) {
      const err = toApiError(e);
      if (err.status === 401) toLogin();
      setError(err);
      return false;
    } finally {
      setBusy(null);
    }
  }

  return { busy, error, run, clearError: () => setError(null) };
}

function CheckRow({ title, children, tone }: { title: string; children: ReactNode; tone?: "ok" | "fail" }) {
  return (
    <div className="grid grid-cols-[6.5rem_1fr] gap-3 px-3 py-2 text-sm">
      <dt
        className={cn(
          "text-xs font-semibold tracking-wide text-muted-foreground uppercase",
          tone === "ok" && "text-success",
          tone === "fail" && "text-critical",
        )}
      >
        {title}
      </dt>
      <dd className="min-w-0 wrap-break-word">{children}</dd>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[6.5rem_1fr] gap-3 py-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 wrap-break-word">{children}</dd>
    </div>
  );
}

function RoleHint({ children }: { children: ReactNode }) {
  return <p className="text-xs text-muted-foreground">{children}</p>;
}

// ---------------- tiến trình sau khi duyệt ----------------

type StepState = "done" | "fail" | "running" | "skipped" | "waiting";

function StepIcon({ state }: { state: StepState }) {
  if (state === "done") return <CheckIcon className="size-4 text-success" aria-label="đạt" />;
  if (state === "fail") return <XIcon className="size-4 text-critical" aria-label="không đạt" />;
  if (state === "running") return <LoaderCircleIcon className="size-4 animate-spin text-progress" aria-label="đang chạy" />;
  if (state === "skipped") return <MinusIcon className="size-4 text-muted-foreground" aria-label="bỏ qua" />;
  return <span className="size-4" aria-hidden />;
}

function ExecutionSteps({ p }: { p: Proposal }) {
  const recheckFailed = p.recheck ? p.recheck.policy === "fail" || p.recheck.dry_run === "fail" : false;
  const check = (v: "pass" | "fail" | undefined): StepState =>
    v === "pass" ? "done" : v === "fail" ? "fail" : p.status === "executing" ? "running" : "waiting";

  const execState: StepState =
    p.status === "executing"
      ? p.recheck
        ? "running"
        : "waiting"
      : p.status === "executed"
        ? "done"
        : recheckFailed
          ? "skipped"
          : "fail";

  const result: { text: string; state: StepState } =
    p.status === "executed"
      ? { text: "Thành công", state: "done" }
      : p.status === "rolled_back"
        ? { text: "Thất bại → đã rollback", state: "fail" }
        : p.status === "escalated"
          ? { text: recheckFailed ? "Dừng ở bước kiểm tra → escalate cho người" : "Thất bại → escalate cho người", state: "fail" }
          : { text: "Đang chờ…", state: "running" };

  const steps: { label: string; state: StepState; note?: string }[] = [
    { label: "Kiểm tra lại policy (quyền, allowlist, namespace boutique, chưa hết hạn)", state: check(p.recheck?.policy) },
    { label: "Chạy lại dry-run ngay trước khi thực thi", state: check(p.recheck?.dry_run) },
    { label: "Thực thi (executor)", state: execState, note: execState === "running" ? "Đang chạy…" : undefined },
    { label: "Kết quả", state: result.state, note: result.text },
  ];

  return (
    <div className="space-y-2.5">
      <ol className="divide-y rounded-lg border bg-card">
        {steps.map((s, i) => (
          <li key={s.label} className="flex items-center gap-2.5 px-3 py-1.5 text-sm">
            <span className="w-4 text-xs text-muted-foreground tabular-nums">{i + 1}.</span>
            <span className="flex-1">{s.label}</span>
            {s.note ? <span className="text-xs text-muted-foreground">{s.note}</span> : null}
            <StepIcon state={s.state} />
          </li>
        ))}
      </ol>
      {p.execution_output ? (
        <pre className="max-h-32 overflow-auto rounded-lg bg-muted p-2.5 font-mono text-xs whitespace-pre-wrap">{p.execution_output}</pre>
      ) : null}
      {p.error ? (
        <pre className="max-h-32 overflow-auto rounded-lg bg-critical/10 p-2.5 font-mono text-xs whitespace-pre-wrap text-critical">
          {p.error}
        </pre>
      ) : null}
      <p className="text-xs text-muted-foreground">
        Duyệt bởi <span className="font-medium text-foreground">{p.approver ?? "—"}</span> lúc {formatDateTime(p.decided_at)}
        {p.finished_at ? <> · xong lúc {formatDateTime(p.finished_at)}</> : null}. Bước 1 hoặc 2 không đạt thì dừng, không
        thực thi.
      </p>
    </div>
  );
}

// ---------------- khu quyết định ----------------

function Note({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warning" }) {
  return (
    <div
      className={cn(
        "flex items-start gap-2 rounded-lg border p-3 text-sm",
        tone === "warning" ? "border-warning/40 bg-warning/10" : "bg-card",
      )}
    >
      <InfoIcon className={cn("mt-0.5 size-4 shrink-0", tone === "warning" ? "text-warning" : "text-muted-foreground")} aria-hidden />
      <div className="min-w-0 space-y-1">{children}</div>
    </div>
  );
}

/** Khu đáy cột phải: chỉ hiện trạng thái / thông tin. Nút thao tác nằm ở header trang (ProposalActions). */
function DecisionArea({ p, incident, user }: { p: Proposal; incident: IncidentDetail; user: User | null }) {
  const now = useNow();
  const isLead = user?.role === "lead";
  const isSre = user?.role === "sre";

  if (isStaleDraft(p, incident)) {
    return (
      <Note>
        <p>
          Incident đã xử lý xong
          {incident.resolved_at ? <> lúc {formatDateTime(incident.resolved_at)}</> : null} (mọi alert đã resolved) trước khi đề
          xuất được gửi duyệt, nên đề xuất này không còn hiệu lực và không cần thao tác gì thêm.
        </p>
        <p className="text-xs text-muted-foreground">
          Nếu sự cố quay lại, hệ thống mở incident mới và agent tạo đề xuất mới cho incident đó.
        </p>
      </Note>
    );
  }

  if (p.status === "draft" || p.status === "expired") {
    return (
      <div className="space-y-1.5">
        {p.status === "expired" ? (
          <p className="text-sm">
            Quá 15 phút chưa có quyết định nên đề xuất đã hết hạn. SRE cần bấm <span className="font-medium">Gửi duyệt lại</span> ở
            góc trên phải.
          </p>
        ) : (
          <p className="text-sm">
            Đề xuất đang ở bản nháp. SRE bấm <span className="font-medium">Gửi duyệt</span> ở góc trên phải thì trở thành requester;
            hết hạn sau 15 phút.
          </p>
        )}
        {!isSre ? <RoleHint>Chỉ SRE gửi duyệt; bấm vẫn gửi lên backend để kiểm tra.</RoleHint> : null}
      </div>
    );
  }

  if (p.status === "pending") {
    const left = countdown(p.expires_at, now);
    return (
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge
            variant="outline"
            className={cn("h-6 gap-1.5 px-2.5 text-sm", left ? "border-warning/40 bg-warning/10 text-warning" : "text-muted-foreground")}
          >
            <TimerIcon aria-hidden />
            {left ? (
              <>
                Hết hạn sau <span className="font-mono font-semibold tabular-nums">{left}</span>
              </>
            ) : (
              "Đã quá hạn — đang chờ backend chuyển sang Hết hạn"
            )}
          </Badge>
          <p className="text-sm">
            Requester: <span className="font-medium">{p.requester ?? "—"}</span>
          </p>
        </div>

        {incident.status === "resolved" ? (
          <Note tone="warning">
            <p>
              Incident đã tự xử lý xong (mọi alert đã resolved) trong lúc chờ duyệt. Cân nhắc{" "}
              <span className="font-medium">Cancel</span> nếu thao tác không còn cần thiết.
            </p>
          </Note>
        ) : null}

        <RoleHint>
          {isLead
            ? "Accept / Cancel ở góc trên phải. Người duyệt phải khác requester (SoD). Duyệt xong hệ thống tự kiểm tra lại policy, chạy lại dry-run rồi thực thi."
            : "Chỉ Team Lead được Accept / Cancel (góc trên phải), và phải khác người gửi duyệt (SoD). Bấm vẫn gửi lên backend để kiểm tra; lần bị chặn được ghi audit log."}
        </RoleHint>
      </div>
    );
  }

  if (p.status === "rejected") {
    return (
      <div className="space-y-1.5 text-sm">
        <p>
          <span className="font-medium">{p.approver ?? "Team Lead"}</span> từ chối lúc {formatDateTime(p.decided_at)}.
        </p>
        <p className="rounded-lg bg-card p-2.5 ring-1 ring-border">
          <span className="text-muted-foreground">Lý do: </span>
          {p.reject_reason ?? "—"}
        </p>
      </div>
    );
  }

  return <ExecutionSteps p={p} />; // executing / executed / rolled_back / escalated
}

// ---------------- nút thao tác ở header trang ----------------

function RejectDialog({
  p,
  open,
  onOpenChange,
  action,
}: {
  p: Proposal;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  action: ProposalActionState;
}) {
  const [reason, setReason] = useState("");
  const reasonOk = reason.trim().length >= MIN_REASON;
  const { busy, error, run } = action;
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="data-[size=default]:sm:max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!reasonOk) return;
            void run("reject", () => rejectProposal(p.id, reason.trim())).then((ok) => {
              if (ok) {
                setReason("");
                onOpenChange(false);
              }
            });
          }}
        >
          <AlertDialogHeader>
            <AlertDialogMedia className="bg-destructive/10 text-destructive">
              <CircleXIcon />
            </AlertDialogMedia>
            <AlertDialogTitle>Từ chối đề xuất?</AlertDialogTitle>
            <AlertDialogDescription>
              <span className="font-mono">{describeAction(p)}</span> sẽ không được thực thi.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor={`reason-${p.id}`}>
              Lý do từ chối <span className="text-destructive">*</span>
            </Label>
            <Textarea
              id={`reason-${p.id}`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required
              minLength={MIN_REASON}
              maxLength={1000}
              rows={3}
              autoFocus
              placeholder="Vd. restart lúc cao điểm quá rủi ro, scale trước"
            />
            <p className="text-xs text-muted-foreground">
              Bắt buộc, ít nhất {MIN_REASON} ký tự. Lý do được lưu làm memory để agent tham khảo ở incident sau.
            </p>
          </div>
          {error ? <ActionError error={error} /> : null}
          <AlertDialogFooter>
            <AlertDialogCancel type="button">Thôi</AlertDialogCancel>
            <Button type="submit" variant="destructive" disabled={!reasonOk || busy !== null}>
              {busy === "reject" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
              Xác nhận từ chối
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/**
 * Nút thao tác của đề xuất chính, đặt ở góc trên phải header trang. Chỉ hiện khi còn việc để làm:
 * nháp / hết hạn (incident chưa xử lý) → Gửi duyệt; chờ duyệt → Accept + Cancel. Trạng thái khác → không có nút.
 */
export function ProposalActions({ incident, action }: { incident: IncidentDetail; action: ProposalActionState }) {
  const { user } = useAuth();
  const [rejecting, setRejecting] = useState(false);
  const p = mainProposal(incident);
  if (!p) return null;
  const isLead = user?.role === "lead";
  const isSre = user?.role === "sre";
  const { busy, run, clearError } = action;

  if ((p.status === "draft" || p.status === "expired") && !isStaleDraft(p, incident)) {
    return (
      <Button
        size="lg"
        className="px-3"
        variant={isSre ? "default" : "outline"}
        disabled={busy !== null}
        title={isSre ? undefined : "Chỉ SRE gửi duyệt; bấm vẫn gửi lên backend để kiểm tra."}
        onClick={() => void run("submit", () => submitProposal(p.id))}
      >
        {busy === "submit" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <SendIcon aria-hidden />}
        {p.status === "expired" ? "Gửi duyệt lại" : "Gửi duyệt"}
      </Button>
    );
  }

  if (p.status === "pending") {
    const leadHint = isLead ? undefined : "Chỉ Team Lead được Accept / Cancel; bấm vẫn gửi lên backend để kiểm tra.";
    return (
      <>
        <Button
          size="lg"
          className="px-3"
          variant={isLead ? "destructive" : "outline"}
          disabled={busy !== null}
          title={leadHint}
          aria-haspopup="dialog"
          onClick={() => {
            clearError();
            setRejecting(true);
          }}
        >
          <CircleXIcon aria-hidden />
          Cancel
        </Button>
        <Button
          size="lg"
          className="px-3"
          variant={isLead ? "default" : "outline"}
          disabled={busy !== null}
          title={leadHint}
          onClick={() => void run("approve", () => approveProposal(p.id))}
        >
          {busy === "approve" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <CircleCheckIcon aria-hidden />}
          Accept
        </Button>
        <RejectDialog key={p.id} p={p} open={rejecting} onOpenChange={setRejecting} action={action} />
      </>
    );
  }

  return null;
}

// ---------------- chi tiết một đề xuất ----------------

function ProposalDetails({ p }: { p: Proposal }) {
  const dryOk = p.dry_run?.ok;
  return (
    <div className="space-y-4">
      <div className="rounded-lg border bg-muted/40 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Thao tác</span>
          <Badge className="bg-foreground text-background">Thay đổi hệ thống</Badge>
        </div>
        <p className="mt-1.5 font-mono text-sm font-semibold break-all">{describeAction(p)}</p>
      </div>

      <dl className="text-sm">
        <Field label="Namespace">
          <span className="font-mono">{p.namespace}</span>
        </Field>
        <Field label="Tạo bởi">{p.created_by === "agent" ? "Agent (từ kết luận RCA)" : p.created_by}</Field>
        <Field label="Tạo lúc">{formatDateTime(p.created_at)}</Field>
        {p.rationale ? <Field label="Lý do">{p.rationale}</Field> : null}
        {p.requester ? (
          <Field label="Requester">
            {p.requester} · gửi lúc {formatDateTime(p.submitted_at)}
          </Field>
        ) : null}
      </dl>

      <section>
        <SectionTitle>Kiểm tra an toàn</SectionTitle>
        <dl className="divide-y rounded-lg border">
          <CheckRow title="Dry-run" tone={dryOk === undefined ? undefined : dryOk ? "ok" : "fail"}>
            {p.dry_run ? (
              <>
                <p className="flex items-center gap-1.5 font-medium">
                  {dryOk ? (
                    <CircleCheckIcon className="size-4 text-success" aria-hidden />
                  ) : (
                    <CircleAlertIcon className="size-4 text-critical" aria-hidden />
                  )}
                  {dryOk ? "server dry-run: OK" : "server dry-run: lỗi"}
                </p>
                {p.dry_run.output ? <p className="mt-1 font-mono text-xs break-all text-muted-foreground">{p.dry_run.output}</p> : null}
              </>
            ) : (
              <span className="text-muted-foreground">Chưa chạy</span>
            )}
          </CheckRow>
          <CheckRow title="Blast radius">
            {p.blast_radius ? (
              <>
                {p.blast_radius.services.length ? p.blast_radius.services.join(", ") : "Không service nào khác"} · {p.blast_radius.pods} pod
              </>
            ) : (
              <span className="text-muted-foreground">Chưa ước lượng (P1)</span>
            )}
          </CheckRow>
          <CheckRow title="Rollback">{p.rollback || <span className="text-muted-foreground">—</span>}</CheckRow>
        </dl>
      </section>
    </div>
  );
}

// ---------------- SRE tự tạo đề xuất ----------------

function CreateProposalForm({
  incident,
  user,
  onChange,
}: {
  incident: IncidentDetail;
  user: User | null;
  onChange: (p: Proposal) => void;
}) {
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState<ProposalAction>("rollout_restart");
  const [target, setTarget] = useState(incident.rca?.root_cause ?? incident.services[0] ?? "");
  const [replicas, setReplicas] = useState(2);
  const { busy, error, run } = useProposalAction(onChange);
  const isSre = user?.role === "sre";
  const listId = `deployments-${incident.id}`;

  if (!open) {
    return (
      <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed p-3">
        <Button variant="outline" onClick={() => setOpen(true)}>
          <FilePlusIcon aria-hidden />
          Tự tạo đề xuất
        </Button>
        <RoleHint>Chỉ có rollout restart · scale (1–3 replica), trong namespace boutique.</RoleHint>
      </div>
    );
  }

  return (
    <form
      className="space-y-3 rounded-lg border p-3"
      onSubmit={(e) => {
        e.preventDefault();
        void run("create", () =>
          createProposal(incident.id, {
            action,
            target: target.trim(),
            replicas: action === "scale" ? replicas : null,
          }),
        ).then((ok) => ok && setOpen(false));
      }}
    >
      <h3 className="text-sm font-semibold">
        Tự tạo đề xuất <span className="font-normal text-muted-foreground">(dùng khi AI không chắc)</span>
      </h3>
      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-1.5">
          <Label htmlFor={`action-${incident.id}`} className="font-normal text-muted-foreground">
            Thao tác
          </Label>
          <Select value={action} onValueChange={(v) => v && setAction(v as ProposalAction)} items={ACTION_LABEL}>
            <SelectTrigger id={`action-${incident.id}`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(Object.keys(ACTION_LABEL) as ProposalAction[]).map((a) => (
                <SelectItem key={a} value={a}>
                  {ACTION_LABEL[a]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`replicas-${incident.id}`} className="font-normal text-muted-foreground">
            Replicas (khi scale)
          </Label>
          <Input
            id={`replicas-${incident.id}`}
            type="number"
            min={1}
            max={3}
            value={replicas}
            disabled={action !== "scale"}
            onChange={(e) => setReplicas(Number(e.target.value))}
          />
        </div>
        <div className="col-span-2 space-y-1.5">
          <Label htmlFor={`target-${incident.id}`} className="font-normal text-muted-foreground">
            Deployment
          </Label>
          <Input
            id={`target-${incident.id}`}
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            list={listId}
            required
            placeholder="paymentservice"
          />
          <datalist id={listId}>
            {BOUTIQUE_DEPLOYMENTS.map((d) => (
              <option key={d} value={d} />
            ))}
          </datalist>
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        Backend kiểm allowlist và chạy dry-run ngay khi tạo; đề xuất ở bản nháp cho tới khi SRE gửi duyệt.
        {!isSre ? " Chỉ SRE được tạo đề xuất; bấm vẫn gửi lên backend để kiểm tra." : null}
      </p>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy !== null || !target.trim()}>
          {busy === "create" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
          Tạo đề xuất
        </Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
          Thôi
        </Button>
      </div>
      {error ? <ActionError error={error} /> : null}
    </form>
  );
}

// ---------------- toàn khối (cột phải) ----------------

export function ProposalSection({
  incident,
  onProposalChange,
  className,
}: {
  incident: IncidentDetail;
  onProposalChange: (p: Proposal) => void;
  className?: string;
}) {
  const { user } = useAuth();
  const proposals = incident.proposals; // mới nhất trước
  const main = mainProposal(incident);
  const stale = main ? isStaleDraft(main, incident) : false;
  const older = proposals.filter((p) => p !== main);
  const canCreate = incident.status !== "resolved" && !proposals.some(isActiveProposal);

  return (
    <Card aria-labelledby="proposals-heading" className={cn("gap-0 py-0", className)}>
      <CardHeader className="shrink-0 border-b py-3">
        <CardTitle id="proposals-heading" className="flex items-center gap-2 font-semibold">
          <WrenchIcon className="size-4 text-primary" aria-hidden />
          Đề xuất khắc phục
        </CardTitle>
        <CardDescription className="truncate">
          {main ? (
            <>
              <span className="font-mono">{main.id}</span>
              {older.length ? ` · ${older.length} đề xuất trước` : null}
            </>
          ) : (
            "Chưa có đề xuất"
          )}
        </CardDescription>
        {main ? (
          <CardAction>
            {stale ? (
              <Badge variant="outline" className="border-border bg-muted text-muted-foreground">
                Không còn hiệu lực
              </Badge>
            ) : (
              <ProposalStatusBadge status={main.status} />
            )}
          </CardAction>
        ) : null}
      </CardHeader>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
        {main ? (
          <ProposalDetails key={main.id} p={main} />
        ) : (
          <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
            {incident.rca?.confidence === "uncertain"
              ? "AI không chắc nên không có đề xuất tự động. SRE có thể tự tạo đề xuất."
              : incident.rca
                ? "Chưa có đề xuất cho incident này."
                : "Chưa có đề xuất. Agent sẽ tạo bản nháp sau khi chẩn đoán xong (MVP-04), hoặc SRE tự tạo."}
          </p>
        )}

        {canCreate ? <CreateProposalForm incident={incident} user={user} onChange={onProposalChange} /> : null}

        {older.length ? (
          <section>
            <SectionTitle>Đề xuất trước</SectionTitle>
            <ul className="divide-y rounded-lg border text-sm">
              {older.map((p) => (
                <li key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                  <span className="font-mono text-xs">{p.id}</span>
                  <span className="font-mono text-xs">{describeAction(p)}</span>
                  <ProposalStatusBadge status={p.status} />
                  <span className="text-xs text-muted-foreground">{formatDateTime(p.decided_at ?? p.created_at)}</span>
                  {p.reject_reason ? <span className="text-xs text-muted-foreground">lý do: {p.reject_reason}</span> : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>

      {main ? (
        <section
          aria-label={main.status === "pending" ? "Quyết định" : "Tiến trình"}
          className="shrink-0 border-t bg-muted/40 p-4 lg:max-h-[60%] lg:overflow-y-auto"
        >
          <h3 className="mb-2.5 text-sm font-semibold">{main.status === "pending" ? "Quyết định" : "Tiến trình"}</h3>
          <DecisionArea key={main.id} p={main} incident={incident} user={user} />
        </section>
      ) : null}
    </Card>
  );
}
