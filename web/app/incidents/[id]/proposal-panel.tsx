"use client";

// Khối đề xuất khắc phục (MVP-12, wireframe 2.5 / 2.6): action, target, dry-run, blast radius, rollback; nút Gửi duyệt
// (SRE), Accept / Cancel (Team Lead) gọi API MVP-06; tiến trình thực thi executing → executed / rolled_back / escalated.
//
// Phân quyền nằm ở BACKEND (src/hitl/policy.py). UI chỉ hiện nút người đang xem được làm (v2.41, role-actions.ts):
// SRE gửi xong thấy "Đã gửi duyệt · chờ Team Lead", Team Lead thấy "Chờ SRE gửi duyệt"; không còn nút sai vai trò để
// bấm rồi bị chặn. Backend vẫn chặn + ghi audit mọi request sai vai trò (tests/safety/).
//
// Bố cục: card đề xuất ở cột phải (desktop) / ngay dưới KPI (màn hẹp) — thấy ngay không cần cuộn qua phần phân tích.
// Mỗi đề xuất ba khu vực ngăn bằng đường kẻ nhẹ: THAO TÁC (lệnh trong code block + nút Gửi duyệt / Duyệt / Từ chối ngay
// bên dưới — quyết định nằm cạnh thứ được quyết định) · THÔNG TIN (namespace, người tạo, thời gian, lý do, kiểm tra an
// toàn) · TIẾN TRÌNH (gửi duyệt, người duyệt, kết quả, đếm ngược, ghi chú vai trò, các bước thực thi).
//
// Incident đã xử lý (mọi alert resolved) mà đề xuất còn nháp / hết hạn: không hiện Gửi duyệt nữa (backend cũng trả 409
// INVALID_STATE "Incident đã đóng"), badge đổi thành "Không còn hiệu lực".
import {
  CheckIcon,
  CircleAlertIcon,
  CircleCheckBigIcon,
  CircleCheckIcon,
  CircleSlashIcon,
  CircleXIcon,
  DatabaseIcon,
  FilePlusIcon,
  InfoIcon,
  LoaderCircleIcon,
  MinusIcon,
  SendIcon,
  ShieldAlertIcon,
  TimerIcon,
  WrenchIcon,
  TriangleAlertIcon,
  XIcon,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { CopyIdButton } from "@/components/copy-id-button";
import { ProposalStatusBadge, StateBadge } from "@/components/incident-badges";
import { CommandBox } from "@/components/command-box";
import { ACTION_LABEL, countdown, describeAction, emptyProposalMessage, formatDateTime, isActiveProposal, kubectlCommand } from "@/components/incident-display";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { findConflicts, inFlightFor } from "@/lib/approvals/conflicts";
import type { ApiError, IncidentDetail, Proposal, ProposalAction, User } from "@/lib/api";
import type { CheckOutcome, RCAResult } from "@/lib/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { BlastRadiusView } from "./blast-radius";
import { approveProposal, createProposal, rejectProposal, submitProposal, toApiError } from "./detail-api";
import { useLoginRedirect, useNow } from "./hooks";
import { preChecks, type CheckState } from "./prechecks";
import { EvidenceRefs } from "./evidence-ref";
import { CHECK_OUTCOME_LABEL, dryRunWhen, podGoneHint, recheckReason, replicaChange, staleDiagnosis, undoCommandNote } from "./proposal-facts";
import { mainProposal, primaryProposals } from "./proposal-select";
import { NoActionBox } from "./rca-panel";
import { canCreateProposal, isStaleDraft, proposalRoleView } from "./role-actions";

export { mainProposal, primaryProposals };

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


/** Gọi một thao tác của MVP-06: giữ trạng thái bận + lỗi; thành công thì đẩy Proposal mới lên trang. */
export function useProposalAction(onChange: (p: Proposal) => void) {
  const toLogin = useLoginRedirect();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  /** Thao tác gây ra `error` (submit / approve / reject / create) — để chỉ hiện lỗi ở MỘT chỗ. */
  const [failed, setFailed] = useState<string | null>(null);

  async function run(name: string, call: () => Promise<Proposal>): Promise<boolean> {
    setBusy(name);
    setError(null);
    setFailed(null);
    try {
      onChange(await call());
      return true;
    } catch (e) {
      const err = toApiError(e);
      if (err.status === 401) toLogin();
      setError(err);
      setFailed(name);
      return false;
    } finally {
      setBusy(null);
    }
  }

  return {
    busy,
    error,
    failed,
    run,
    clearError: () => {
      setError(null);
      setFailed(null);
    },
  };
}

function CheckRow({ title, children, tone }: { title: string; children: ReactNode; tone?: "ok" | "fail" }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-3 px-3 py-2.5">
      <dt
        className={cn(
          "pt-0.5 text-xs font-medium text-muted-foreground",
          tone === "ok" && "text-success",
          tone === "fail" && "text-critical",
        )}
      >
        {title}
      </dt>
      <dd className="min-w-0 text-sm font-medium text-foreground wrap-break-word">{children}</dd>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] items-baseline gap-3 py-1.5">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-sm font-medium text-foreground wrap-break-word">{children}</dd>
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
  // G6-17: not_run = bước này không chạy vì bước trước đã chặn (trước đây ghi "fail" nên UI đánh ✗ sai bước)
  const check = (v: CheckOutcome | undefined): StepState =>
    v === "pass" ? "done" : v === "fail" ? "fail" : v === "not_run" ? "skipped" : p.status === "executing" ? "running" : "waiting";
  const reason = recheckReason(p);
  const hint = podGoneHint(p);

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
    { label: `Kiểm tra lại policy (quyền, allowlist, namespace ${p.namespace}, chưa hết hạn)`, state: check(p.recheck?.policy) },
    {
      label: "Chạy lại dry-run ngay trước khi thực thi",
      state: check(p.recheck?.dry_run),
      note: p.recheck?.dry_run === "not_run" ? CHECK_OUTCOME_LABEL.not_run : undefined,
    },
    { label: "Thực thi (executor)", state: execState, note: execState === "running" ? "Đang chạy…" : undefined },
    { label: "Kết quả", state: result.state, note: result.text },
  ];

  return (
    <div className="flex h-full flex-col gap-2.5">
      <ol className="flex flex-1 flex-col divide-y rounded-lg border bg-card @2xl:[&>li]:flex-1">
        {steps.map((s, i) => (
          <li key={s.label} className="flex items-center gap-2.5 px-3 py-2 text-sm">
            <span className="w-4 text-xs text-muted-foreground tabular-nums">{i + 1}.</span>
            <span
              className={cn(
                "flex-1",
                s.state === "waiting" || s.state === "skipped" ? "font-normal text-muted-foreground opacity-70" : "font-medium text-foreground",
              )}
            >
              {s.label}
            </span>
            {s.note ? <span className="text-xs text-muted-foreground">{s.note}</span> : null}
            <StepIcon state={s.state} />
          </li>
        ))}
      </ol>
      {reason ? (
        <p className="rounded-lg bg-critical/10 p-2.5 text-xs text-critical">
          <span className="font-semibold">Vì sao dừng: </span>
          {reason}
        </p>
      ) : null}
      {hint ? (
        <div className="space-y-1 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
          <p className="font-medium">{hint.title}</p>
          <p className="text-muted-foreground">{hint.next} Tạo ở mục &quot;Tạo đề xuất&quot; bên dưới.</p>
        </div>
      ) : null}
      {p.execution_output ? (
        <pre className="max-h-32 overflow-auto rounded-lg bg-muted p-2.5 font-mono text-xs whitespace-pre-wrap">{p.execution_output}</pre>
      ) : null}
      {p.error && !(reason && p.error.endsWith(reason)) ? (
        <pre className="max-h-32 overflow-auto rounded-lg bg-critical/10 p-2.5 font-mono text-xs whitespace-pre-wrap text-critical">
          {p.error}
        </pre>
      ) : null}
      <p className="text-xs text-muted-foreground">
        {p.finished_at ? <>Xong lúc {formatDateTime(p.finished_at)}. </> : null}Bước 1 hoặc 2 không đạt thì dừng, không thực
        thi.
      </p>
    </div>
  );
}

// ---------------- kiểm tra trước khi duyệt · trùng / xung đột ----------------

function CheckStateIcon({ state }: { state: CheckState }) {
  if (state === "ok") return <CheckIcon className="mt-0.5 size-4 shrink-0 text-success" aria-label="đạt" />;
  if (state === "fail") return <XIcon className="mt-0.5 size-4 shrink-0 text-critical" aria-label="không đạt" />;
  return <MinusIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-label="chưa rõ" />;
}

/** Soi trước luật backend sẽ kiểm khi Accept (prechecks.ts). Không phải kết luận "policy passed". */
function PreCheckList({ p, user }: { p: Proposal; user: User | null }) {
  const now = useNow();
  const checks = preChecks(p, user, now);
  return (
    <section aria-label="Kiểm tra trước khi duyệt">
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">
        Kiểm tra trước khi duyệt <span className="font-normal">(backend kiểm lại khi duyệt)</span>
      </p>
      <ul className="divide-y rounded-lg border bg-card text-sm">
        {checks.map((c) => (
          <li key={c.id} className="flex items-start gap-2 px-3 py-2">
            <CheckStateIcon state={c.state} />
            <span className="min-w-0">
              <span className={cn("font-medium text-foreground", c.state === "fail" && "text-critical")}>{c.label}</span>
              <span className="text-xs text-muted-foreground"> · {c.note}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Đề xuất pending khác cùng namespace/target (§5.3) và đề xuất đang thực thi cùng Deployment, trong incident này. */
function useConflictInfo(p: Proposal, incident: IncidentDetail) {
  const now = useNow(5000);
  if (p.status !== "pending") return { conflicts: [], inFlight: [] };
  return { conflicts: findConflicts(incident.proposals, now).get(p.id) ?? [], inFlight: inFlightFor(p, incident.proposals) };
}

/** Badge + tooltip; chỉ thông tin, KHÔNG khoá nút Accept (backend không có luật này — B8). */
function ConflictBadges({ p, incident }: { p: Proposal; incident: IncidentDetail }) {
  const { conflicts, inFlight } = useConflictInfo(p, incident);
  if (!conflicts.length && !inFlight.length) return null;
  const isConflict = conflicts.some((c) => c.kind === "conflict");
  return (
    <>
      {conflicts.length ? (
        <Tooltip>
          <TooltipTrigger render={<span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50" />}>
            <StateBadge icon={TriangleAlertIcon} className="border-warning/40 bg-warning/10 text-warning">
              {isConflict ? "Xung đột" : "Trùng đề xuất"}
            </StateBadge>
          </TooltipTrigger>
          <TooltipContent>
            Cùng deployment/{p.target} ({p.namespace}) với {conflicts.map((c) => c.other.id).join(", ")}
            {isConflict ? " nhưng khác thao tác." : " và cùng thao tác."}
          </TooltipContent>
        </Tooltip>
      ) : null}
      {inFlight.length ? (
        <Tooltip>
          <TooltipTrigger render={<span tabIndex={0} className="inline-flex rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50" />}>
            <StateBadge icon={LoaderCircleIcon} className="border-progress/40 bg-progress/10 text-progress">
              Đang thay đổi cùng Deployment
            </StateBadge>
          </TooltipTrigger>
          <TooltipContent>
            {inFlight.map((o) => o.id).join(", ")} đang thực thi trên deployment/{p.target}. Chỉ xét trong incident này, có thể
            chưa đủ.
          </TooltipContent>
        </Tooltip>
      ) : null}
    </>
  );
}

/** Bản chữ của ConflictBadges cho hộp thoại Accept (spec: hộp thoại nhắc lại cảnh báo). */
function ConflictWarning({ p, incident }: { p: Proposal; incident: IncidentDetail }) {
  const { conflicts, inFlight } = useConflictInfo(p, incident);
  if (!conflicts.length && !inFlight.length) return null;
  return (
    <div role="note" className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
      <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <div className="min-w-0 space-y-1">
        {conflicts.map((c) => (
          <p key={c.other.id}>
            {c.kind === "conflict" ? "Xung đột" : "Trùng"} với <span className="font-mono">{c.other.id}</span> (cùng
            deployment/{p.target}): <span className="font-mono">{describeAction(c.other)}</span>
          </p>
        ))}
        {inFlight.map((o) => (
          <p key={o.id}>
            <span className="font-mono">{o.id}</span> đang thực thi trên cùng Deployment.
          </p>
        ))}
      </div>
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

/** Khu TIẾN TRÌNH: chỉ hiện trạng thái / thông tin. Nút thao tác nằm ngay dưới lệnh đề xuất (khu THAO TÁC). */
function DecisionArea({ p, incident, user }: { p: Proposal; incident: IncidentDetail; user: User | null }) {
  const now = useNow();
  const where = "ngay dưới lệnh đề xuất";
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
        <p className="text-sm text-muted-foreground">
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
            Quá 15 phút chưa có quyết định nên đề xuất đã hết hạn. SRE cần bấm <span className="font-medium">Gửi duyệt lại</span>{" "}
            {where}.
          </p>
        ) : (
          <p className="text-sm">
            Đề xuất đang ở bản nháp. SRE bấm <span className="font-medium">Gửi duyệt</span> {where} thì trở thành người gửi duyệt; hết
            hạn sau 15 phút.
          </p>
        )}
        {isSre && !incident.commander ? <RoleHint>Gửi duyệt sẽ nhận bạn làm Incident Commander của incident này.</RoleHint> : null}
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
        </div>

        {incident.status === "resolved" && isLead ? (
          <Note tone="warning">
            <p>
              Incident đã tự xử lý xong (mọi alert đã resolved) trong lúc chờ duyệt. Cân nhắc{" "}
              <span className="font-medium">Từ chối</span> nếu thao tác không còn cần thiết.
            </p>
          </Note>
        ) : null}

        {/* Danh sách soi trước luật duyệt chỉ dành cho người duyệt; SRE đã thấy "Đã gửi duyệt" ngay dưới lệnh. */}
        {isLead ? (
          <>
            <PreCheckList p={p} user={user} />
            <RoleHint>
              {`Duyệt / Từ chối ${where}. Người duyệt phải khác người gửi duyệt (SoD). Duyệt xong hệ thống tự kiểm tra lại policy, chạy lại dry-run rồi thực thi.`}
            </RoleHint>
          </>
        ) : null}
      </div>
    );
  }

  if (p.status === "rejected") {
    return (
      <div className="text-sm">
        <p className="rounded-lg bg-card p-2.5 ring-1 ring-border">
          <span className="text-muted-foreground">Lý do: </span>
          {p.reject_reason ?? "—"}
        </p>
      </div>
    );
  }

  return <ExecutionSteps p={p} />; // executing / executed / rolled_back / escalated
}

// ---------------- nút thao tác (trong khối đề xuất) ----------------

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
            <p className="flex justify-between gap-3 text-xs text-muted-foreground">
              <span>Bắt buộc, {MIN_REASON}–1000 ký tự.</span>
              <span className="shrink-0 tabular-nums">{reason.length}/1000</span>
            </p>
          </div>
          {/* G4-10: lý do reject vào memory của agent — nói rõ trước khi Team Lead bấm xác nhận. */}
          <div role="note" className="flex gap-2 rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs leading-5">
            <DatabaseIcon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
            <p>
              <span className="font-semibold">Lý do này sẽ được lưu vào memory của agent</span>, kèm tên bạn, đề xuất và
              incident. Những lần chẩn đoán sau trên cùng service sẽ tra lại để tránh đề xuất lặp lại. Team Lead có thể thu
              hồi ở trang Kho tri thức.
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

const MAX_COMMENT = 500; // ApproveRequest.comment: max_length=500

/** Một dòng tóm tắt trong hộp thoại Accept. */
function ConfirmRow({ label, children, warn }: { label: string; children: ReactNode; warn?: boolean }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] items-baseline gap-3 px-3 py-2">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className={cn("min-w-0 text-sm font-medium text-foreground wrap-break-word", warn && "text-warning")}>{children}</dd>
    </div>
  );
}

/**
 * Xác nhận Accept (spec F3, HITL §12): KHÔNG gọi API cho tới khi bấm "Accept & thực thi". Nhắc lại lệnh, namespace,
 * target, replicas, dry-run, blast radius, rollback, thời gian còn lại; ghi chú tuỳ chọn (≤ 500 ký tự). Focus mặc định
 * ở "Thôi", Esc = huỷ. Hết hạn khi đang mở → nút xác nhận khoá (backend cũng trả 410).
 */
function ApproveDialog({
  p,
  incident,
  open,
  onOpenChange,
  action,
}: {
  p: Proposal;
  incident: IncidentDetail;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  action: ProposalActionState;
}) {
  const [comment, setComment] = useState("");
  const cancelRef = useRef<HTMLButtonElement>(null);
  const now = useNow();
  const left = countdown(p.expires_at, now);
  const { busy, error, run } = action;
  const dryOk = p.dry_run?.ok;
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent
        initialFocus={cancelRef}
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto data-[size=default]:sm:max-w-lg data-[size=default]:lg:max-w-4xl"
      >
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!left) return;
            void run("approve", () => approveProposal(p.id, comment.trim() || null)).then((ok) => {
              if (ok) {
                setComment("");
                onOpenChange(false);
              }
            });
          }}
        >
          <AlertDialogHeader>
            <AlertDialogMedia className="bg-primary/10 text-primary">
              <CircleCheckIcon />
            </AlertDialogMedia>
            <AlertDialogTitle>Duyệt và thực thi đề xuất?</AlertDialogTitle>
            <AlertDialogDescription>
              Sau khi xác nhận, hệ thống kiểm tra lại policy, chạy lại dry-run rồi thực thi trên cluster.
            </AlertDialogDescription>
          </AlertDialogHeader>

          <pre className="max-h-24 overflow-auto rounded-lg border bg-muted/50 px-3 py-2 font-mono text-sm font-semibold break-all whitespace-pre-wrap">
            <code>{describeAction(p)}</code>
          </pre>

          <ConflictWarning p={p} incident={incident} />

          {/* Hai cột ngang trên màn rộng, cao bằng nhau (grid stretch + dòng flex-1 giãn đều): trái = thông tin lệnh,
              phải = ảnh hưởng / hoàn tác / ghi chú. */}
          <div className="grid gap-4 lg:grid-cols-2">
            <dl className="flex flex-col divide-y rounded-lg border text-sm lg:[&>div]:flex-1 lg:[&>div]:content-center">
              <ConfirmRow label="Namespace">
                <span className="font-mono">{p.namespace}</span>
              </ConfirmRow>
              <ConfirmRow label="Đối tượng">
                <span className="font-mono">deployment/{p.target}</span>
              </ConfirmRow>
              {p.action === "delete_pod" ? (
                <ConfirmRow label="Pod bị xoá">
                  <span className="font-mono break-all">{p.pod ?? "?"}</span>
                </ConfirmRow>
              ) : null}
              {p.action === "rollout_undo" ? (
                <>
                  <ConfirmRow label="Revision">
                    <span className="tabular-nums">
                      {p.from_revision ?? "?"} → {p.revision ?? "?"}
                    </span>
                  </ConfirmRow>
                  <ConfirmRow label="Thay đổi khi quay về">
                    <span className="font-mono break-all">{p.undo_diff || "—"}</span>
                  </ConfirmRow>
                </>
              ) : null}
              {p.action === "scale" ? (
                <ConfirmRow label="Số replica" warn={replicaChange(p).from == null}>
                  <ReplicaChange p={p} />
                </ConfirmRow>
              ) : null}
              <ConfirmRow label="Dry-run" warn={dryOk === false}>
                {p.dry_run ? (dryOk ? "server dry-run: OK" : "server dry-run: lỗi") : "Chưa chạy"}
                {p.dry_run ? <DryRunWhen p={p} /> : null}
              </ConfirmRow>
              {p.evidence_ids?.length ? (
                <ConfirmRow label="Căn cứ">
                  <EvidenceRefs ids={p.evidence_ids} />
                </ConfirmRow>
              ) : null}
              <ConfirmRow label="Người gửi duyệt">{p.requester ?? "—"}</ConfirmRow>
              <ConfirmRow label="Còn lại" warn={!left}>
                {left ? <span className="font-mono tabular-nums">{left}</span> : "Đã hết hạn, không thể duyệt"}
              </ConfirmRow>
            </dl>

            <div className="flex flex-col gap-4">
              <dl className="flex flex-1 flex-col divide-y rounded-lg border text-sm lg:[&>div]:flex-1 lg:[&>div]:content-center">
                <ConfirmRow label="Phạm vi ảnh hưởng" warn={p.blast_radius?.disruption === "brief"}>
                  <BlastRadiusView p={p} />
                </ConfirmRow>
                <ConfirmRow label="Hoàn tác" warn={!p.rollback}>
                  {p.rollback || "Không có hướng dẫn rollback"}
                </ConfirmRow>
              </dl>

              {/* Bộ đếm ký tự nằm cùng hàng nhãn → đáy ô ghi chú thẳng hàng đáy khung trái. */}
              <div className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-2">
                  <Label htmlFor={`comment-${p.id}`}>
                    Ghi chú <span className="font-normal text-muted-foreground">(tuỳ chọn)</span>
                  </Label>
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {comment.length}/{MAX_COMMENT}
                  </span>
                </div>
                <Textarea
                  id={`comment-${p.id}`}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  maxLength={MAX_COMMENT}
                  rows={2}
                  placeholder="Vd. đã báo team payment trước khi restart"
                />
              </div>
            </div>
          </div>

          {error ? <ActionError error={error} /> : null}

          <AlertDialogFooter>
            <AlertDialogCancel ref={cancelRef} type="button">
              Thôi
            </AlertDialogCancel>
            <Button type="submit" disabled={!left || busy !== null}>
              {busy === "approve" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <CircleCheckIcon aria-hidden />}
              Accept &amp; thực thi
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** Dòng trạng thái thay cho nút của vai trò khác (role-actions.ts): "Đã gửi duyệt · chờ Team Lead", "Chờ SRE gửi duyệt". */
export function ProposalRoleNote({ p, incident, className }: { p: Proposal; incident: IncidentDetail; className?: string }) {
  const { user } = useAuth();
  const now = useNow();
  const { note } = proposalRoleView(p, incident, user, now);
  if (!note) return null;
  const Icon = note.tone === "success" ? CircleCheckBigIcon : InfoIcon;
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-2.5 rounded-lg border p-3 text-sm",
        note.tone === "success" ? "border-success/40 bg-success/10" : "bg-muted/40",
        className,
      )}
    >
      <Icon className={cn("mt-0.5 size-4 shrink-0", note.tone === "success" ? "text-success" : "text-muted-foreground")} aria-hidden />
      <div className="min-w-0 space-y-0.5">
        <p className={cn("text-sm font-semibold text-foreground", note.tone === "success" && "text-success")}>{note.title}</p>
        <p className="text-xs text-muted-foreground">{note.detail}</p>
      </div>
    </div>
  );
}

/**
 * Nút thao tác của MỘT đề xuất, chỉ khi người đang xem được làm (v2.41): SRE (IC hoặc chưa có IC) → Gửi duyệt cho nháp /
 * hết hạn; Team Lead → Từ chối + Duyệt cho đề xuất chờ duyệt (cả hai mở hộp thoại, chưa gọi API). Hết giờ duyệt → khoá
 * cả hai trong ≤ 1 s (useNow) và trang tự tải lại một lượt (RefetchAtExpiry). Vai trò khác → không có nút, xem
 * ProposalRoleNote. Card tiến trình đầu trang (G5-33) dùng lại đúng component này.
 */
export function ProposalButtons({ p, incident, action }: { p: Proposal; incident: IncidentDetail; action: ProposalActionState }) {
  const { user } = useAuth();
  const now = useNow();
  const [rejecting, setRejecting] = useState(false);
  const [approving, setApproving] = useState(false);
  const { busy, run, clearError } = action;
  const { buttons } = proposalRoleView(p, incident, user, now);

  if (buttons === "submit") {
    return (
      <Button size="lg" className="px-3" disabled={busy !== null} onClick={() => void run("submit", () => submitProposal(p.id))}>
        {busy === "submit" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <SendIcon aria-hidden />}
        {p.status === "expired" ? "Gửi duyệt lại" : "Gửi duyệt"}
      </Button>
    );
  }

  if (buttons === "decide") {
    const expired = !countdown(p.expires_at, now);
    const hint = expired ? "Đã hết hạn duyệt — SRE cần gửi duyệt lại." : undefined;
    return (
      <>
        <Button
          size="lg"
          className="px-3"
          variant={expired ? "outline" : "destructive"}
          disabled={busy !== null || expired}
          title={hint}
          aria-haspopup="dialog"
          onClick={() => {
            clearError();
            setRejecting(true);
          }}
        >
          <CircleXIcon aria-hidden />
          Từ chối
        </Button>
        <Button
          size="lg"
          className="px-3"
          variant={expired ? "outline" : "default"}
          disabled={busy !== null || expired}
          title={hint}
          aria-haspopup="dialog"
          onClick={() => {
            clearError();
            setApproving(true); // chưa gọi API: chỉ mở hộp thoại xác nhận
          }}
        >
          {busy === "approve" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <CircleCheckIcon aria-hidden />}
          Duyệt
        </Button>
        <RejectDialog key={p.id} p={p} open={rejecting} onOpenChange={setRejecting} action={action} />
        <ApproveDialog key={`approve-${p.id}`} p={p} incident={incident} open={approving} onOpenChange={setApproving} action={action} />
      </>
    );
  }

  return null;
}

// ---------------- chi tiết một đề xuất: THAO TÁC · THÔNG TIN · TIẾN TRÌNH ----------------

/** Khu vực trong card, ngăn bằng đường kẻ nhẹ (divide-y ở card). */
function Zone({ title, hint, children, ...rest }: { title: string; hint?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section aria-label={title} className="min-w-0 p-4" {...rest}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold tracking-tight text-foreground">{title}</h3>
        {hint ? <div className="text-xs text-muted-foreground">{hint}</div> : null}
      </div>
      {children}
    </section>
  );
}

/** 1. THAO TÁC — lệnh đề xuất trong code block; lệnh dài tự xuống dòng, không làm vỡ layout. `children`: nút quyết định. */
function ActionZone({ p, children }: { p: Proposal; children?: ReactNode }) {
  return (
    <Zone
      title="Thao tác"
      hint={
        <span className="flex flex-wrap items-center gap-1.5">
          <Badge variant="outline" className="font-mono">
            {ACTION_LABEL[p.action]}
          </Badge>
          <Badge className="bg-foreground text-background">Thay đổi hệ thống</Badge>
        </span>
      }
    >
      {kubectlCommand(p) ? (
        <CommandBox command={kubectlCommand(p)!} />
      ) : (
        <pre className="max-h-32 overflow-auto rounded-lg border bg-muted/50 px-3 py-2 font-mono text-sm font-semibold break-all whitespace-pre-wrap">
          <code>{describeAction(p)}</code>
        </pre>
      )}
      {children}
    </Zone>
  );
}

/** "N → M" replica của scale, nói rõ số trước lấy lúc nào (G6-17: trước đây luôn "? → M" lúc duyệt). */
function ReplicaChange({ p }: { p: Proposal }) {
  const r = replicaChange(p);
  return (
    <span>
      <span className="tabular-nums">
        {r.from ?? "?"} → {r.to ?? "?"}
      </span>
      <span className="ml-1.5 text-xs text-muted-foreground">
        {r.measured === "executed"
          ? "(số trước khi chạy)"
          : r.measured === "created"
            ? "(số hiện tại đọc lúc tạo đề xuất)"
            : "(không đọc được số replica hiện tại)"}
      </span>
    </span>
  );
}

/** Dry-run này của lúc nào (G6-17). */
function DryRunWhen({ p }: { p: Proposal }) {
  const now = useNow();
  const when = dryRunWhen(p.dry_run, now);
  return when ? <span className="block text-xs font-normal text-muted-foreground">{when}</span> : null;
}

/** 2a. THÔNG TIN — các trường cơ bản (namespace, người tạo, thời gian, lý do). */
function InfoFields({ p, rca }: { p: Proposal; rca: RCAResult | null }) {
  const stale = staleDiagnosis(p, rca);
  const undoNote = undoCommandNote(p);
  return (
    <dl className="text-sm">
      <Field label="Mã đề xuất">
        <span className="inline-flex min-w-0 items-center gap-1">
          <span className="truncate font-mono">{p.id}</span>
          <CopyIdButton value={p.id} />
        </span>
      </Field>
      <Field label="Namespace">
        <span className="font-mono">{p.namespace}</span>
      </Field>
      <Field label="Tạo bởi">{p.created_by === "agent" ? "Agent (từ kết luận RCA)" : p.created_by}</Field>
      <Field label="Tạo lúc">{formatDateTime(p.created_at)}</Field>
      {p.evidence_ids?.length ? (
        <Field label="Căn cứ">
          <EvidenceRefs ids={p.evidence_ids} />
        </Field>
      ) : null}
      {stale ? (
        <Field label="Chẩn đoán">
          <span className="text-warning">
            Đề xuất từ lần chẩn đoán lúc {formatDateTime(stale.proposalAt)}; kết luận đang hiện là của lần {formatDateTime(stale.rcaAt)}
          </span>
        </Field>
      ) : null}
      {p.action === "scale" ? (
        <Field label="Số replica">
          <ReplicaChange p={p} />
        </Field>
      ) : null}
      {p.action === "rollout_undo" ? (
        <>
          <Field label="Revision">
            <span className="tabular-nums">
              {p.from_revision ?? "?"} → {p.revision ?? "?"}
            </span>
          </Field>
          <Field label="Thay đổi khi quay về">
            <span className="font-mono text-xs break-all">{p.undo_diff || "—"}</span>
            {undoNote ? <span className="mt-0.5 block text-xs text-muted-foreground">{undoNote}</span> : null}
          </Field>
        </>
      ) : null}
    </dl>
  );
}

/** 2b. Bảng kiểm tra an toàn (dry-run, phạm vi ảnh hưởng, hoàn tác) — cùng hàng lưới với bảng Tiến trình để bằng nhau. */
function SafetyChecks({ p }: { p: Proposal }) {
  const dryOk = p.dry_run?.ok;
  return (
    <dl className="flex h-full flex-col divide-y rounded-lg border @2xl:[&>div]:flex-1 @2xl:[&>div]:content-center">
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
            {p.dry_run.output ? <p className="mt-1 text-xs font-normal break-all text-muted-foreground">{p.dry_run.output}</p> : null}
            <DryRunWhen p={p} />
          </>
        ) : (
          <span className="text-muted-foreground">Chưa chạy</span>
        )}
      </CheckRow>
      <CheckRow title="Phạm vi ảnh hưởng">
        <BlastRadiusView p={p} detailed />
      </CheckRow>
      <CheckRow title="Hoàn tác">{p.rollback || <span className="text-muted-foreground">—</span>}</CheckRow>
    </dl>
  );
}

/** Tóm tắt phê duyệt ở đầu khu TIẾN TRÌNH: gửi duyệt · người duyệt · kết quả (chỉ từ trường của Proposal). */
function ApprovalSummary({ p, stale = false }: { p: Proposal; stale?: boolean }) {
  const none = <span className="text-muted-foreground">—</span>;
  return (
    <dl className="text-sm">
      <Field label="Gửi duyệt">
        {p.requester ? (
          <>
            <span className="font-semibold text-foreground">{p.requester}</span>
            <span className="text-xs font-normal text-muted-foreground"> · {formatDateTime(p.submitted_at)}</span>
          </>
        ) : (
          <span className="font-normal text-muted-foreground">Chưa gửi duyệt</span>
        )}
      </Field>
      <Field label="Người duyệt">
        {p.approver ? (
          <>
            <span className="font-semibold text-foreground">{p.approver}</span>
            {p.decided_at ? <span className="text-xs font-normal text-muted-foreground"> · {formatDateTime(p.decided_at)}</span> : null}
          </>
        ) : p.status === "pending" ? (
          <span className="font-normal text-muted-foreground">Đang chờ Team Lead</span>
        ) : (
          none
        )}
      </Field>
      <Field label="Kết quả">
        {stale ? (
          <StateBadge icon={CircleSlashIcon} className="border-border bg-muted text-muted-foreground">
            Không còn hiệu lực
          </StateBadge>
        ) : (
          <ProposalStatusBadge status={p.status} />
        )}
      </Field>
      <Field label="Lý do">{p.rationale || <span className="font-normal text-muted-foreground">—</span>}</Field>
    </dl>
  );
}

// ---------------- SRE tự tạo đề xuất ----------------

function CreateProposalForm({
  incident,
  onChange,
}: {
  incident: IncidentDetail;
  onChange: (p: Proposal) => void;
}) {
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState<ProposalAction>("rollout_restart");
  const [target, setTarget] = useState(incident.rca?.root_cause ?? incident.services[0] ?? "");
  const [replicas, setReplicas] = useState(2);
  const { busy, error, run } = useProposalAction(onChange);
  const listId = `deployments-${incident.id}`;

  if (!open) {
    return (
      <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed p-3">
        <Button variant="outline" onClick={() => setOpen(true)}>
          <FilePlusIcon aria-hidden />
          Tự tạo đề xuất
        </Button>
        <RoleHint>
          Chỉ có rollout restart · scale (1–3 replica) · delete pod (1 pod, hệ thống chọn pod), trong namespace của app.
        </RoleHint>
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
      <p className="text-sm text-muted-foreground">
        Backend kiểm allowlist và chạy dry-run ngay khi tạo; đề xuất ở bản nháp cho tới khi SRE gửi duyệt.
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

// ---------------- một khối đề xuất · toàn khối ----------------

/** Lề cuộn khi nhảy tới anchor: chừa chiều cao top bar dính (--app-header-height). */
const ANCHOR_OFFSET = "scroll-mt-[calc(var(--app-header-height)+1rem)]";

/** Tải lại trang một lượt ngay sau expires_at (spec F3: "at 0, disable and refetch once"). */
function RefetchAtExpiry({ expiresAt, onExpire }: { expiresAt: string | null; onExpire?: () => void }) {
  useEffect(() => {
    if (!expiresAt || !onExpire) return;
    const delay = Date.parse(expiresAt) - Date.now() + 1000; // +1 s: để backend kịp coi là đã hết hạn
    if (!Number.isFinite(delay) || delay < 0) return;
    const timer = setTimeout(onExpire, delay);
    return () => clearTimeout(timer);
  }, [expiresAt, onExpire]);
  return null;
}

/**
 * Một đề xuất: THAO TÁC (lệnh + nút quyết định) · (THÔNG TIN | TIẾN TRÌNH). Anchor #proposal-{id}; khối đầu tiên còn
 * mang anchor #quyet-dinh (đích nút "Duyệt" ở trang Tổng quan). Mỗi khối có trạng thái bận / lỗi riêng — duyệt đề xuất
 * này không đụng tới đề xuất kia. `inline` (nhiều đề xuất chờ duyệt): thêm dòng tiêu đề riêng (ID, trạng thái, trùng /
 * xung đột) vì header card không còn chỉ nói về một đề xuất.
 */
function ProposalBlock({
  p,
  incident,
  user,
  onChange,
  inline,
  decisionAnchor = false,
}: {
  p: Proposal;
  incident: IncidentDetail;
  user: User | null;
  onChange: (p: Proposal) => void;
  inline: boolean;
  decisionAnchor?: boolean;
}) {
  const stale = isStaleDraft(p, incident);
  const action = useProposalAction(onChange);
  return (
    <article id={`proposal-${p.id}`} aria-label={`Đề xuất ${p.id}`} className={cn("min-w-0 divide-y", ANCHOR_OFFSET)}>
      {inline ? (
        <div className="flex flex-wrap items-center gap-2 bg-muted/40 px-4 py-2.5">
          <span className="font-mono text-sm font-semibold">{p.id}</span>
          <ProposalStatusBadge status={p.status} />
          <ConflictBadges p={p} incident={incident} />
        </div>
      ) : null}
      <ActionZone p={p}>
        {/* Nút quyết định ngay dưới lệnh; rỗng (ẩn) khi đề xuất không còn việc để làm. Cột hẹp: nút chia đều bề ngang. */}
        <div
          id={decisionAnchor ? "quyet-dinh" : undefined}
          className={cn("mt-3 flex flex-wrap gap-2 empty:hidden [&>button]:flex-1", ANCHOR_OFFSET)}
        >
          <ProposalButtons p={p} incident={incident} action={action} />
        </div>
        <ProposalRoleNote p={p} incident={incident} className="mt-3" />
        {/* Lỗi Accept / Cancel đã hiện trong hộp thoại; ở đây chỉ lỗi Gửi duyệt (không có hộp thoại). */}
        {action.error && action.failed === "submit" ? (
          <ActionError error={action.error} onDismiss={action.clearError} className="mt-3" />
        ) : null}
      </ActionZone>
      {/* THÔNG TIN | TIẾN TRÌNH: 2 hàng × 2 cột từ @2xl để 2 bảng (Dry-run/Phạm vi/Hoàn tác và Các bước thực thi)
          luôn bắt đầu thẳng hàng nhau ở trên và cao bằng nhau tới đáy; màn hẹp vẫn xếp dọc theo thứ tự tự nhiên. */}
      <div className="grid @2xl:grid-cols-2">
        <section aria-label="Thông tin" className="min-w-0 px-4 pt-4 pb-3 @2xl:col-start-1 @2xl:row-start-1 @2xl:border-r">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold tracking-tight text-foreground">Thông tin</h3>
          </div>
          <InfoFields p={p} rca={incident.rca} />
        </section>
        <div className="min-w-0 px-4 pb-4 @2xl:col-start-1 @2xl:row-start-2 @2xl:border-r">
          <SafetyChecks p={p} />
        </div>
        <section
          aria-label="Tiến trình"
          className="min-w-0 border-t px-4 pt-4 pb-3 @2xl:col-start-2 @2xl:row-start-1 @2xl:border-t-0"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold tracking-tight text-foreground">Tiến trình</h3>
            {p.status === "pending" && !stale ? <div className="text-xs text-muted-foreground">Đang chờ quyết định</div> : null}
          </div>
          <ApprovalSummary p={p} stale={stale} />
        </section>
        <div className="min-w-0 px-4 pb-4 @2xl:col-start-2 @2xl:row-start-2">
          <DecisionArea p={p} incident={incident} user={user} />
        </div>
      </div>
    </article>
  );
}

/**
 * Nút Gửi duyệt cho bản nháp / đề xuất hết hạn nằm ở danh sách phụ (khi incident đang có đề xuất chờ duyệt, khối chính
 * dành cho đề xuất pending). Trạng thái bận / lỗi riêng.
 */
function SubmitRowAction({ p, incident, onChange }: { p: Proposal; incident: IncidentDetail; onChange: (p: Proposal) => void }) {
  const action = useProposalAction(onChange);
  return (
    <span className="ml-auto flex basis-full flex-col items-end gap-2 sm:basis-auto">
      <ProposalButtons p={p} incident={incident} action={action} />
      {action.error ? <ActionError error={action.error} onDismiss={action.clearError} className="w-full" /> : null}
    </span>
  );
}

export function ProposalSection({
  incident,
  onProposalChange,
  onRefresh,
  className,
}: {
  incident: IncidentDetail;
  onProposalChange: (p: Proposal) => void;
  /** Tải lại incident (dùng khi một đề xuất vừa hết hạn duyệt). */
  onRefresh?: () => void;
  className?: string;
}) {
  const { user } = useAuth();
  const proposals = incident.proposals; // mới nhất trước
  const primary = primaryProposals(incident);
  const multi = primary.length > 1;
  const main = primary[0] ?? null;
  const stale = main ? isStaleDraft(main, incident) : false;
  const rest = proposals.filter((p) => !primary.includes(p));
  const canCreate = canCreateProposal(user) && incident.status !== "resolved" && !proposals.some(isActiveProposal);

  // Deep link #proposal-{id} / #quyet-dinh (từ worklist / Tổng quan): dữ liệu tải sau nên trình duyệt không tự cuộn —
  // cuộn một lần.
  const scrolled = useRef(false);
  useEffect(() => {
    const hash = window.location.hash;
    if (scrolled.current || !(hash.startsWith("#proposal") || hash === "#quyet-dinh")) return;
    let el = document.getElementById(decodeURIComponent(hash.slice(1)));
    // #quyet-dinh rỗng (đề xuất không còn việc để làm) bị ẩn → cuộn tới cả card đề xuất.
    if (hash === "#quyet-dinh" && (!el || el.offsetParent === null)) el = document.getElementById("proposals");
    if (el) {
      scrolled.current = true;
      el.scrollIntoView({ block: "start" });
    }
  }, [proposals.length]);

  return (
    <section id="proposals" aria-labelledby="proposals-heading" className={cn("@container space-y-3", ANCHOR_OFFSET, className)}>
      {primary
        .filter((p) => p.status === "pending")
        .map((p) => (
          <RefetchAtExpiry key={p.id} expiresAt={p.expires_at} onExpire={onRefresh} />
        ))}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 id="proposals-heading" className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
            <WrenchIcon className="size-4 shrink-0 text-primary" aria-hidden />
            Đề xuất khắc phục
          </h3>
          {multi ? (
            <p className="mt-0.5 truncate text-xs text-muted-foreground">
              {primary.length} đề xuất đang chờ duyệt · gần hết hạn trước
            </p>
          ) : !main ? (
            <p className="mt-0.5 truncate text-xs text-muted-foreground">Chưa có đề xuất</p>
          ) : rest.length ? (
            <p className="mt-0.5 truncate text-xs text-muted-foreground">{rest.length} đề xuất trước</p>
          ) : null}
        </div>
        {main && !multi ? (
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            <ConflictBadges p={main} incident={incident} />
            {stale ? (
              <StateBadge icon={CircleSlashIcon} className="border-border bg-muted text-muted-foreground">
                Không còn hiệu lực
              </StateBadge>
            ) : (
              <ProposalStatusBadge status={main.status} />
            )}
          </div>
        ) : null}
      </div>

      <div className="min-w-0 divide-y rounded-lg border bg-card">
        {primary.length ? (
          primary.map((p, i) => (
            <ProposalBlock
              key={p.id}
              p={p}
              incident={incident}
              user={user}
              onChange={onProposalChange}
              inline={multi}
              decisionAnchor={i === 0}
            />
          ))
        ) : (
          <div className="space-y-3 p-4">
            {/* G6-17: no_action hiện đủ hộp (lý do, bước gợi ý, chuyển cho ai, nguồn); Không chắc nêu lý do trong câu. */}
            {incident.rca?.no_action ? <NoActionBox rca={incident.rca} incidentId={incident.id} /> : null}
            <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
              {emptyProposalMessage(incident.rca)}
            </p>
          </div>
        )}

        {canCreate ? (
          <div className="p-4">
            <CreateProposalForm incident={incident} onChange={onProposalChange} />
          </div>
        ) : null}

        {rest.length ? (
          <Zone title={multi ? "Đề xuất khác" : "Đề xuất trước"}>
            <ul className="divide-y rounded-lg border text-sm">
              {rest.map((p) => (
                <li
                  key={p.id}
                  id={`proposal-${p.id}`}
                  className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2", ANCHOR_OFFSET)}
                >
                  <span className="font-mono text-sm font-medium text-foreground break-all">{describeAction(p)}</span>
                  <ProposalStatusBadge status={p.status} />
                  <span className="font-mono text-xs text-muted-foreground">{p.id}</span>
                  <span className="text-xs text-muted-foreground">{formatDateTime(p.decided_at ?? p.created_at)}</span>
                  {p.reject_reason ? <span className="text-xs text-muted-foreground">lý do: {p.reject_reason}</span> : null}
                  {(p.status === "draft" || p.status === "expired") && !isStaleDraft(p, incident) ? (
                    <SubmitRowAction p={p} incident={incident} onChange={onProposalChange} />
                  ) : null}
                </li>
              ))}
            </ul>
          </Zone>
        ) : null}
      </div>
    </section>
  );
}
