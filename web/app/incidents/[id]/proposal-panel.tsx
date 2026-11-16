"use client";

// Khối đề xuất khắc phục (MVP-12, wireframe 2.5 / 2.6): action, target, dry-run, blast radius, rollback; nút Gửi duyệt
// (SRE), Accept / Cancel (Team Lead) gọi API MVP-06; tiến trình thực thi executing → executed / rolled_back / escalated.
//
// Phân quyền nằm ở BACKEND (src/hitl/policy.py). Nút sai vai trò vẫn hiện (kiểu phụ, có ghi chú) và vẫn gọi API để
// backend chặn + ghi audit log — PRD F7: "SRE bấm Approve thì bị chặn và hiện lý do" (bước 3 kịch bản demo).
import {
  CheckIcon,
  CircleAlertIcon,
  CircleCheckIcon,
  CircleXIcon,
  LoaderCircleIcon,
  MinusIcon,
  SendIcon,
  ShieldAlertIcon,
  TimerIcon,
  XIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { ApiError, IncidentDetail, Proposal, ProposalAction, User } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

import { ProposalStatusBadge } from "./badges";
import { approveProposal, createProposal, rejectProposal, submitProposal, toApiError } from "./detail-api";
import { ACTION_LABEL, countdown, describeAction, formatDateTime, isActiveProposal } from "./display";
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

function ActionError({ error }: { error: ApiError }) {
  const title = ERROR_TITLE[error.status] ?? (error.status ? `Lỗi ${error.status}` : "Không kết nối được backend");
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
    >
      <ShieldAlertIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>
        <p className="font-semibold">
          {title}
          {error.status ? <span className="ml-1.5 font-mono text-xs font-normal">{error.status} {error.code}</span> : null}
        </p>
        <p>{error.message}</p>
        {error.status === 403 ? <p className="mt-1 text-xs opacity-80">Lần thử này đã được ghi vào audit log.</p> : null}
      </div>
    </div>
  );
}

/** Gọi một thao tác của MVP-06: giữ trạng thái bận + lỗi; thành công thì đẩy Proposal mới lên trang. */
function useProposalAction(onChange: (p: Proposal) => void) {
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

function Box({ title, children, tone }: { title: string; children: ReactNode; tone?: "ok" | "fail" }) {
  return (
    <section
      className={cn(
        "rounded-md border border-dashed p-3",
        tone === "ok" && "border-emerald-300 dark:border-emerald-800",
        tone === "fail" && "border-red-300 dark:border-red-800",
      )}
    >
      <h4 className="mb-1.5 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h4>
      <div className="text-sm">{children}</div>
    </section>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-0.5">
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
  if (state === "done") return <CheckIcon className="size-4 text-emerald-600" aria-label="đạt" />;
  if (state === "fail") return <XIcon className="size-4 text-red-600" aria-label="không đạt" />;
  if (state === "running") return <LoaderCircleIcon className="size-4 animate-spin text-violet-600" aria-label="đang chạy" />;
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
    <div className="space-y-3">
      <ol className="divide-y rounded-md border">
        {steps.map((s, i) => (
          <li key={s.label} className="flex items-center gap-3 px-3 py-2 text-sm">
            <span className="w-4 text-xs text-muted-foreground tabular-nums">{i + 1}.</span>
            <span className="flex-1">{s.label}</span>
            {s.note ? <span className="text-xs text-muted-foreground">{s.note}</span> : null}
            <StepIcon state={s.state} />
          </li>
        ))}
      </ol>
      {p.execution_output ? (
        <pre className="overflow-x-auto rounded-md bg-muted p-2.5 font-mono text-xs whitespace-pre-wrap">{p.execution_output}</pre>
      ) : null}
      {p.error ? (
        <pre className="overflow-x-auto rounded-md bg-red-50 p-2.5 font-mono text-xs whitespace-pre-wrap text-red-800 dark:bg-red-950 dark:text-red-200">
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

function DecisionArea({ p, user, onChange }: { p: Proposal; user: User | null; onChange: (p: Proposal) => void }) {
  const now = useNow();
  const { busy, error, run, clearError } = useProposalAction(onChange);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const isLead = user?.role === "lead";
  const isSre = user?.role === "sre";

  if (p.status === "draft" || p.status === "expired") {
    return (
      <div className="space-y-3">
        {p.status === "expired" ? (
          <p className="text-sm">Quá 15 phút chưa có quyết định nên đề xuất đã hết hạn. SRE cần gửi duyệt lại.</p>
        ) : (
          <p className="text-sm">Đề xuất đang ở bản nháp. SRE gửi duyệt thì trở thành requester; hết hạn sau 15 phút.</p>
        )}
        <Button
          variant={isSre ? "default" : "outline"}
          disabled={busy !== null}
          onClick={() => void run("submit", () => submitProposal(p.id))}
        >
          {busy === "submit" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <SendIcon aria-hidden />}
          {p.status === "expired" ? "Gửi duyệt lại" : "Gửi duyệt"}
        </Button>
        {!isSre ? <RoleHint>Chỉ SRE gửi duyệt; bấm vẫn gửi lên backend để kiểm tra.</RoleHint> : null}
        {error ? <ActionError error={error} /> : null}
      </div>
    );
  }

  if (p.status === "pending") {
    const left = countdown(p.expires_at, now);
    const reasonOk = reason.trim().length >= MIN_REASON;
    return (
      <div className="space-y-3">
        <p
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm",
            left ? "border-amber-300 text-amber-900 dark:border-amber-700 dark:text-amber-200" : "text-muted-foreground",
          )}
        >
          <TimerIcon className="size-4" aria-hidden />
          {left ? (
            <>
              Hết hạn sau <span className="font-mono font-semibold tabular-nums">{left}</span>
            </>
          ) : (
            "Đã quá hạn — đang chờ backend chuyển sang Hết hạn"
          )}
        </p>
        <p className="text-sm">
          Requester: <span className="font-medium">{p.requester ?? "—"}</span>
        </p>

        <div className="flex flex-wrap gap-2">
          <Button
            variant={isLead ? "default" : "outline"}
            disabled={busy !== null}
            onClick={() => {
              setRejecting(false);
              void run("approve", () => approveProposal(p.id));
            }}
          >
            {busy === "approve" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <CircleCheckIcon aria-hidden />}
            Accept
          </Button>
          <Button
            variant={isLead ? "destructive" : "outline"}
            disabled={busy !== null}
            aria-expanded={rejecting}
            onClick={() => {
              clearError();
              setRejecting((v) => !v);
            }}
          >
            <CircleXIcon aria-hidden />
            Cancel
          </Button>
        </div>

        {rejecting ? (
          <form
            className="space-y-2 rounded-md border p-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (!reasonOk) return;
              void run("reject", () => rejectProposal(p.id, reason.trim())).then((ok) => {
                if (ok) {
                  setRejecting(false);
                  setReason("");
                }
              });
            }}
          >
            <label htmlFor={`reason-${p.id}`} className="text-sm font-medium">
              Lý do từ chối <span className="text-destructive">*</span>
            </label>
            <textarea
              id={`reason-${p.id}`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required
              minLength={MIN_REASON}
              maxLength={1000}
              rows={3}
              autoFocus
              placeholder="Vd. restart lúc cao điểm quá rủi ro, scale trước"
              className="w-full rounded-lg border border-input bg-transparent px-2.5 py-1.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30"
            />
            <p className="text-xs text-muted-foreground">
              Bắt buộc, ít nhất {MIN_REASON} ký tự. Lý do được lưu làm memory để agent tham khảo ở incident sau.
            </p>
            <div className="flex gap-2">
              <Button type="submit" variant="destructive" size="sm" disabled={!reasonOk || busy !== null}>
                {busy === "reject" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : null}
                Xác nhận từ chối
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={() => setRejecting(false)}>
                Thôi
              </Button>
            </div>
          </form>
        ) : null}

        {error ? <ActionError error={error} /> : null}

        <RoleHint>
          {isLead
            ? "Người duyệt phải khác requester (SoD). Duyệt xong hệ thống tự kiểm tra lại policy, chạy lại dry-run rồi thực thi."
            : "Chỉ Team Lead được Accept / Cancel, và phải khác người gửi duyệt (SoD). Bấm vẫn gửi lên backend để kiểm tra; lần bị chặn được ghi audit log."}
        </RoleHint>
      </div>
    );
  }

  if (p.status === "rejected") {
    return (
      <div className="space-y-1 text-sm">
        <p>
          <span className="font-medium">{p.approver ?? "Team Lead"}</span> từ chối lúc {formatDateTime(p.decided_at)}.
        </p>
        <p className="rounded-md bg-muted p-2.5">
          <span className="text-muted-foreground">Lý do: </span>
          {p.reject_reason ?? "—"}
        </p>
      </div>
    );
  }

  return <ExecutionSteps p={p} />; // executing / executed / rolled_back / escalated
}

// ---------------- một đề xuất ----------------

function ProposalCard({ p, user, onChange }: { p: Proposal; user: User | null; onChange: (p: Proposal) => void }) {
  const dryOk = p.dry_run?.ok;
  return (
    <Card>
      <CardHeader className="border-b">
        <CardTitle className="flex flex-wrap items-center gap-2">
          Đề xuất <span className="font-mono">{p.id}</span>
        </CardTitle>
        <CardDescription>Tạo lúc {formatDateTime(p.created_at)}</CardDescription>
        <CardAction>
          <ProposalStatusBadge status={p.status} />
        </CardAction>
      </CardHeader>
      <CardContent className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4">
          <dl className="text-sm">
            <Field label="Thao tác">
              <span className="font-mono font-semibold">{describeAction(p)}</span>
              <span className="ml-2 inline-flex rounded-full bg-foreground px-2 py-0.5 text-xs text-background">
                Thay đổi hệ thống
              </span>
            </Field>
            <Field label="Namespace">
              <span className="font-mono">{p.namespace}</span>
            </Field>
            <Field label="Tạo bởi">{p.created_by === "agent" ? "Agent (từ kết luận RCA)" : p.created_by}</Field>
            {p.rationale ? <Field label="Lý do">{p.rationale}</Field> : null}
            {p.requester ? (
              <Field label="Requester">
                {p.requester} · gửi lúc {formatDateTime(p.submitted_at)}
              </Field>
            ) : null}
          </dl>
          <div className="grid gap-3 md:grid-cols-3">
            <Box title="Dry-run" tone={dryOk === undefined ? undefined : dryOk ? "ok" : "fail"}>
              {p.dry_run ? (
                <>
                  <p className="flex items-center gap-1.5 font-medium">
                    {dryOk ? (
                      <CircleCheckIcon className="size-4 text-emerald-600" aria-hidden />
                    ) : (
                      <CircleAlertIcon className="size-4 text-red-600" aria-hidden />
                    )}
                    {dryOk ? "server dry-run: OK" : "server dry-run: lỗi"}
                  </p>
                  {p.dry_run.output ? (
                    <p className="mt-1 font-mono text-xs break-all text-muted-foreground">{p.dry_run.output}</p>
                  ) : null}
                </>
              ) : (
                <span className="text-muted-foreground">Chưa chạy</span>
              )}
            </Box>
            <Box title="Blast radius">
              {p.blast_radius ? (
                <>
                  {p.blast_radius.services.length ? p.blast_radius.services.join(", ") : "Không service nào khác"} ·{" "}
                  {p.blast_radius.pods} pod
                </>
              ) : (
                <span className="text-muted-foreground">Chưa ước lượng (P1)</span>
              )}
            </Box>
            <Box title="Rollback">{p.rollback || <span className="text-muted-foreground">—</span>}</Box>
          </div>
        </div>
        <section aria-label="Quyết định" className="rounded-lg border bg-muted/20 p-4">
          <h3 className="mb-3 font-semibold">{p.status === "pending" ? "Quyết định" : "Tiến trình"}</h3>
          <DecisionArea p={p} user={user} onChange={onChange} />
        </section>
      </CardContent>
    </Card>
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
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" onClick={() => setOpen(true)}>
          Tự tạo đề xuất
        </Button>
        <RoleHint>Chỉ có rollout restart · scale (1–3 replica), trong namespace boutique.</RoleHint>
      </div>
    );
  }

  return (
    <form
      className="space-y-3 rounded-lg border p-4"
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
      <h3 className="font-semibold">
        Tự tạo đề xuất <span className="text-sm font-normal text-muted-foreground">(dùng khi AI không chắc)</span>
      </h3>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1 text-sm">
          <span className="text-muted-foreground">Thao tác</span>
          <select
            value={action}
            onChange={(e) => setAction(e.target.value as ProposalAction)}
            className="h-8 w-full rounded-lg border border-input bg-transparent px-2 text-sm dark:bg-input/30"
          >
            {(Object.keys(ACTION_LABEL) as ProposalAction[]).map((a) => (
              <option key={a} value={a}>
                {ACTION_LABEL[a]}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="text-muted-foreground">Deployment</span>
          <Input value={target} onChange={(e) => setTarget(e.target.value)} list={listId} required placeholder="paymentservice" />
          <datalist id={listId}>
            {BOUTIQUE_DEPLOYMENTS.map((d) => (
              <option key={d} value={d} />
            ))}
          </datalist>
        </label>
        <label className="space-y-1 text-sm">
          <span className="text-muted-foreground">Replicas (khi scale)</span>
          <Input
            type="number"
            min={1}
            max={3}
            value={replicas}
            disabled={action !== "scale"}
            onChange={(e) => setReplicas(Number(e.target.value))}
          />
        </label>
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

// ---------------- toàn khối ----------------

export function ProposalSection({
  incident,
  onProposalChange,
}: {
  incident: IncidentDetail;
  onProposalChange: (p: Proposal) => void;
}) {
  const { user } = useAuth();
  const proposals = incident.proposals; // mới nhất trước
  const main = proposals.find(isActiveProposal) ?? proposals[0] ?? null;
  const older = proposals.filter((p) => p !== main);
  const canCreate = incident.status !== "resolved" && !proposals.some(isActiveProposal);

  return (
    <section aria-labelledby="proposals-heading" className="space-y-4">
      <h2 id="proposals-heading" className="text-xl font-semibold tracking-tight">
        Đề xuất khắc phục
      </h2>

      {main ? (
        <ProposalCard key={main.id} p={main} user={user} onChange={onProposalChange} />
      ) : (
        <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          {incident.rca?.confidence === "uncertain"
            ? "AI không chắc nên không có đề xuất tự động. SRE có thể tự tạo đề xuất."
            : incident.rca
              ? "Chưa có đề xuất cho incident này."
              : "Chưa có đề xuất. Agent sẽ tạo bản nháp sau khi chẩn đoán xong (MVP-04), hoặc SRE tự tạo."}
        </p>
      )}

      {canCreate ? <CreateProposalForm incident={incident} user={user} onChange={onProposalChange} /> : null}

      {older.length ? (
        <div>
          <h3 className="mb-2 text-sm font-semibold">Đề xuất trước</h3>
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
        </div>
      ) : null}
    </section>
  );
}
