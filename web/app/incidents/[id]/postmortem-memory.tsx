import { BrainIcon } from "lucide-react";

import { FAULT_TYPE_LABEL } from "@/components/incident-display";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { MEMORY_VI, REMEDIATION_EFFECT_VI } from "@/lib/i18n";
import type { FaultType, PostMortemMemory, RemediationEffect } from "@/lib/types";

import { memoryServiceError } from "./postmortem";

const TITLE = "Dùng làm kinh nghiệm cho agent";
const SELECT_CLASS = "h-8 w-full rounded-lg border border-input bg-card px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:opacity-50";

export function MemoryConfirmation({ memory, draft }: { memory: PostMortemMemory | null; draft: boolean }) {
  const fields: { label: string; value: string | null | undefined; mono?: boolean }[] = [
    { label: MEMORY_VI.service, value: memory?.service, mono: true },
    { label: MEMORY_VI.faultType, value: memory?.fault_type ? FAULT_TYPE_LABEL[memory.fault_type] : null },
    { label: MEMORY_VI.remediation, value: memory ? REMEDIATION_EFFECT_VI[memory.remediation] : null },
  ];
  return (
    <section className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <BrainIcon className="size-4 shrink-0 text-primary" aria-hidden />
          {TITLE}
        </h3>
        <Badge variant="outline" className={!draft && memory?.use ? "border-success/30 bg-success/10 text-success" : "text-muted-foreground"}>
          {draft ? "Chờ SRE xác nhận" : memory?.use ? MEMORY_VI.used : MEMORY_VI.unused}
        </Badge>
      </div>
      <dl className="grid divide-y rounded-lg border bg-card sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {fields.map(({ label, value, mono }) => (
          <div key={label} className="min-w-0 px-3.5 py-2.5">
            <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
            <dd className={mono ? "mt-1 font-mono text-sm font-semibold text-foreground wrap-break-word" : "mt-1 text-sm font-semibold text-foreground wrap-break-word"}>
              {value ?? "—"}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function MemoryEditor({
  memory,
  onChange,
  disabled,
}: {
  memory: PostMortemMemory;
  onChange: (memory: PostMortemMemory) => void;
  disabled: boolean;
}) {
  const serviceError = memoryServiceError(memory);
  return (
    <fieldset disabled={disabled} className="space-y-3 rounded-lg border bg-muted/20 px-4 pt-2 pb-4">
      <legend className="px-1 text-sm font-semibold">{TITLE}</legend>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1.5 text-xs font-medium text-muted-foreground">
          <span className="block">{MEMORY_VI.service}</span>
          <Input
            className="bg-card font-mono text-foreground"
            placeholder="Ví dụ cartservice"
            value={memory.service ?? ""}
            onChange={(e) => onChange({ ...memory, service: e.target.value || null })}
            required={memory.use}
            aria-invalid={!!serviceError}
            aria-describedby={serviceError ? "pm-service-error" : undefined}
          />
        </label>
        <label className="space-y-1.5 text-xs font-medium text-muted-foreground">
          <span className="block">{MEMORY_VI.faultType}</span>
          <select
            className={SELECT_CLASS + " text-foreground"}
            value={memory.fault_type ?? ""}
            onChange={(e) => onChange({ ...memory, fault_type: (e.target.value as FaultType) || null })}
          >
            <option value="">Chưa xác định</option>
            {Object.entries(FAULT_TYPE_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="space-y-1.5 text-xs font-medium text-muted-foreground">
          <span className="block">{MEMORY_VI.remediation}</span>
          <select
            className={SELECT_CLASS + " text-foreground"}
            value={memory.remediation}
            onChange={(e) => onChange({ ...memory, remediation: e.target.value as RemediationEffect })}
          >
            {Object.entries(REMEDIATION_EFFECT_VI).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      {serviceError ? <p id="pm-service-error" className="text-xs text-destructive">{serviceError}</p> : null}
      <label className="flex items-center gap-2 text-sm font-medium">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={memory.use}
          aria-describedby="pm-chaos-note"
          onChange={(e) => onChange({ ...memory, use: e.target.checked })}
        />
        Cho phép agent dùng bản này khi chẩn đoán live
      </label>
      <p id="pm-chaos-note" className="text-xs text-muted-foreground">
        Với incident từ thử nghiệm chaos, chỉ bật nếu bạn muốn agent dùng kết quả thử nghiệm cho các lần chẩn đoán live sau.
      </p>
    </fieldset>
  );
}
