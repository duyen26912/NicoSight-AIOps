"use client";

// Drawer chi tiết một bản ghi audit (MVP-16): đủ metadata backend trả về, chỉ đọc — không có nút sửa / xoá.
import { LockIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { AuditRecord } from "@/lib/types";

import {
  actionClass,
  actionLabel,
  formatFull,
  incidentOf,
  OUTCOME_CLASS,
  OUTCOME_LABEL,
  reasonOf,
  RESOURCE_LABEL,
  resourceType,
  roleLabel,
} from "./display";

export function AuditDetail({ record, onClose }: { record: AuditRecord | null; onClose: () => void }) {
  return (
    <Sheet open={record !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto data-[side=right]:sm:max-w-lg">
        {record ? <DetailBody r={record} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function DetailBody({ r }: { r: AuditRecord }) {
  const role = roleLabel(r);
  const reason = reasonOf(r);
  const incident = incidentOf(r);
  const hasDetail = Object.keys(r.detail).length > 0;

  return (
    <>
      <SheetHeader className="border-b">
        <SheetTitle className="flex items-center gap-2">
          Bản ghi audit <span className="font-mono text-muted-foreground">#{r.id}</span>
        </SheetTitle>
        <SheetDescription className="flex items-center gap-1.5">
          <LockIcon className="size-3.5" />
          Chỉ đọc · append-only, không sửa / xoá được
        </SheetDescription>
      </SheetHeader>

      <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-x-3 gap-y-3 px-4 text-sm">
        <Row label="Thời gian">
          <span className="tabular-nums">{formatFull(r.at)}</span>
          <div className="font-mono text-xs text-muted-foreground">{r.at}</div>
        </Row>
        <Row label="Actor">
          <span className="font-mono">{r.actor}</span>
        </Row>
        <Row label="Vai trò">{role ?? <Muted />}</Row>
        <Row label="Hành động">
          <Badge variant="outline" className={actionClass(r.action)}>
            {actionLabel(r.action)}
          </Badge>
          <span className="ml-2 font-mono text-xs text-muted-foreground">{r.action}</span>
        </Row>
        <Row label="Resource">
          <span className="text-muted-foreground">{RESOURCE_LABEL[resourceType(r)]}</span>
          {r.target ? <div className="font-mono break-all">{r.target}</div> : null}
        </Row>
        {incident ? (
          <Row label="Incident">
            <Link href={`/incidents/${incident}`} className="font-mono underline underline-offset-4">
              {incident}
            </Link>
          </Row>
        ) : null}
        <Row label="Kết quả">
          <Badge variant="outline" className={OUTCOME_CLASS[r.outcome]}>
            {OUTCOME_LABEL[r.outcome]}
          </Badge>
        </Row>
        <Row label="Lý do">{reason ? <span className="break-words">{reason}</span> : <Muted />}</Row>
      </dl>

      <section className="flex flex-col gap-2 px-4">
        <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Detail</h3>
        {hasDetail ? (
          <pre className="overflow-x-auto rounded-md border bg-muted px-3 py-2 font-mono text-xs leading-relaxed">
            {JSON.stringify(r.detail, null, 2)}
          </pre>
        ) : (
          <p className="text-sm text-muted-foreground">Không có thông tin thêm.</p>
        )}
      </section>

      <section className="flex flex-col gap-2 px-4 pb-6">
        <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Hash chain</h3>
        <Hash label="prev_hash" value={r.prev_hash} />
        <Hash label="hash" value={r.hash} />
        <p className="text-xs text-muted-foreground">hash = sha256(prev_hash + JSON chuẩn hoá các trường còn lại).</p>
      </section>
    </>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </>
  );
}

function Muted() {
  return <span className="text-muted-foreground">—</span>;
}

function Hash({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="font-mono text-xs break-all">{value}</div>
    </div>
  );
}
