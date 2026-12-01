"use client";

// Drawer chi tiết một bản ghi audit (MVP-16): đủ metadata backend trả về, CHỈ ĐỌC — không có nút sửa / xoá.
// Bố cục (Enterprise Observability): header cố định (tiêu đề, #ID, badge kết quả, thông báo chỉ đọc) · Thông tin bản
// ghi (lưới 2 cột) · Thông tin hành động · Hash chain (prev / current hash, copy từng hash, chú thích SHA256).
// Không tự hiển thị "Verified": trạng thái xác minh hash chain chỉ đến từ backend (chain_ok, banner đầu trang).
import { CheckIcon, ClipboardListIcon, CopyIcon, InfoIcon, Link2Icon, LockIcon, XIcon, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { AuditRecord } from "@/lib/types";

import { ActionBadge, OutcomeBadge } from "./badges";
import { formatFull, incidentOf, reasonOf, RESOURCE_LABEL, resourceType, roleLabel } from "./display";

export function AuditDetail({ record, onClose }: { record: AuditRecord | null; onClose: () => void }) {
  return (
    <Sheet open={record !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="flex w-full flex-col gap-0 p-0 data-[side=right]:sm:max-w-lg">
        {record ? <DetailBody r={record} /> : null}
      </SheetContent>
    </Sheet>
  );
}

const Muted = () => <span className="text-muted-foreground">—</span>;

/** Một khu vực: tiêu đề có icon (+ mô tả), ngăn với khu vực trước bằng đường kẻ nhẹ. */
function Section({ icon: Icon, title, description, children }: { icon: LucideIcon; title: string; description?: string; children: ReactNode }) {
  return (
    <section className="space-y-4 border-t px-5 py-5 first:border-t-0">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          {title}
        </h3>
        {description ? <p className="mt-1 pl-6 text-sm text-muted-foreground">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

/** Ô thông tin trong lưới 2 cột: nhãn xám 12px trên, giá trị 14px dưới. */
function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-sm text-foreground">{children}</dd>
    </div>
  );
}

/** Dòng nhãn – giá trị (khu vực Thông tin hành động). */
function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-1 sm:grid-cols-[7.5rem_minmax(0,1fr)] sm:gap-3">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-sm text-foreground">{children}</dd>
    </div>
  );
}

function CopyButton({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const done = (s: "copied" | "failed") => {
    setState(s);
    setTimeout(() => setState("idle"), 2000);
  };
  const copy = () => {
    if (!navigator.clipboard) return done("failed");
    navigator.clipboard.writeText(value).then(
      () => done("copied"),
      () => done("failed"),
    );
  };
  return (
    <Button variant="outline" size="xs" onClick={copy} aria-label={`Sao chép ${label}`} aria-live="polite" className="shrink-0">
      {state === "copied" ? <CheckIcon aria-hidden /> : state === "failed" ? <XIcon aria-hidden /> : <CopyIcon aria-hidden />}
      {state === "copied" ? "Đã sao chép" : state === "failed" ? "Không sao chép được" : "Sao chép"}
    </Button>
  );
}

/** Một hash: nhãn + nút copy riêng; giá trị đầy đủ, font mono, xuống dòng an toàn (không tràn drawer). */
function HashField({ label, value }: { label: string; value: string }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm text-muted-foreground">{label}</span>
        <CopyButton value={value} label={label} />
      </div>
      <p className="rounded-md bg-muted/60 px-3 py-2 font-mono text-xs leading-relaxed break-all text-foreground">{value}</p>
    </div>
  );
}

function DetailBody({ r }: { r: AuditRecord }) {
  const role = roleLabel(r);
  const reason = reasonOf(r);
  const incident = incidentOf(r);
  const hasDetail = Object.keys(r.detail).length > 0;

  return (
    <>
      {/* Header đứng yên, chỉ phần thân bên dưới cuộn → nút đóng (X) của Sheet luôn ở góc trên phải. */}
      <SheetHeader className="shrink-0 gap-2 border-b px-5 py-4 pr-12">
        <SheetTitle className="text-base font-semibold">Chi tiết bản ghi audit</SheetTitle>
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-2xl leading-8 font-semibold tabular-nums">#{r.id}</span>
          <OutcomeBadge outcome={r.outcome} />
        </div>
        <SheetDescription className="flex items-center gap-1.5 text-sm">
          <LockIcon className="size-3.5 shrink-0" aria-hidden />
          Chỉ đọc · Append-only · Không thể chỉnh sửa hoặc xóa
        </SheetDescription>
      </SheetHeader>

      <div className="min-h-0 flex-1 overflow-y-auto">
      <Section icon={InfoIcon} title="Thông tin bản ghi">
        <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
          <Field label="Thời gian">
            <span className="tabular-nums">{formatFull(r.at)}</span>
            <span className="mt-0.5 block font-mono text-xs text-muted-foreground">{r.at}</span>
          </Field>
          <Field label="Người thực hiện">
            <span className="font-mono">{r.actor}</span>
          </Field>
          <Field label="Vai trò">{role ?? <Muted />}</Field>
          <Field label="Đối tượng">{RESOURCE_LABEL[resourceType(r)]}</Field>
          {incident ? (
            <Field label="Incident">
              <Link href={`/incidents/${incident}`} className="font-mono text-primary underline-offset-4 hover:underline">
                {incident}
              </Link>
            </Field>
          ) : null}
        </dl>
      </Section>

      <Section icon={ClipboardListIcon} title="Thông tin hành động">
        <dl className="space-y-3">
          <Row label="Hành động">
            <span className="flex flex-wrap items-center gap-2">
              <ActionBadge action={r.action} />
              <span className="font-mono text-xs text-muted-foreground">{r.action}</span>
            </span>
          </Row>
          <Row label="Mã đối tượng">{r.target ? <span className="font-mono break-all">{r.target}</span> : <Muted />}</Row>
          <Row label="Kết quả">
            <OutcomeBadge outcome={r.outcome} />
          </Row>
          <Row label="Lý do">{reason ? <span className="break-words">{reason}</span> : <Muted />}</Row>
          <Row label="Chi tiết">
            {hasDetail ? (
              <pre className="max-h-64 overflow-auto rounded-md bg-muted/60 px-3 py-2 font-mono text-xs leading-relaxed whitespace-pre-wrap break-all">
                {JSON.stringify(r.detail, null, 2)}
              </pre>
            ) : (
              <span className="text-muted-foreground">Không có thông tin thêm</span>
            )}
          </Row>
        </dl>
      </Section>

      <Section icon={Link2Icon} title="Chuỗi hash" description="Thông tin xác thực tính toàn vẹn bản ghi">
        <HashField label="Hash trước" value={r.prev_hash} />
        <HashField label="Hash hiện tại" value={r.hash} />
        <p className="text-xs text-muted-foreground">
          Thuật toán SHA256: <span className="font-mono">hash = sha256(prev_hash + JSON chuẩn hoá các trường còn lại)</span>
        </p>
      </Section>
      </div>
    </>
  );
}
