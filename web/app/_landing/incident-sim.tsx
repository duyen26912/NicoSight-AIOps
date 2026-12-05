"use client";

// Interactive Demo: người xem bấm qua từng giai đoạn của một incident mẫu. Dữ liệu là kịch bản (sim.ts), ghi nhãn
// "Mô phỏng"; muốn thao tác trên hệ thống thật thì đăng nhập.
import { ArrowRightIcon, CheckIcon, RotateCcwIcon, XCircleIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { cn } from "@/lib/utils";

import { decide, REQUESTER, SIM_ALERTS, SIM_EVIDENCE, SIM_STAGES, SIM_TOOLS, type Approver, type Decision } from "./sim";
import { BTN_ON_DARK, BTN_PRIMARY, FOCUS, Heading, Section } from "./ui";

const PANEL = "rounded-xl border border-white/10 bg-white/5 px-4 py-3";
const APPROVERS: Approver[] = ["sre1", "sre2", "lead1"];

export function IncidentSim() {
  const [stage, setStage] = useState(0);
  const [decision, setDecision] = useState<(Decision & { by: Approver }) | null>(null);
  const last = SIM_STAGES.length - 1;

  function reset() {
    setStage(0);
    setDecision(null);
  }

  return (
    <Section id="demo" className="bg-[#020617] text-white">
      <div className="[&_h2]:text-white [&_p]:text-[#94A3B8]">
        <Heading id="demo" title="Xem NicoSight xử lý một sự cố" lead="Đi qua từng giai đoạn của incident payment rò rỉ bộ nhớ, rồi thử phê duyệt bằng từng tài khoản." />
      </div>
      <div data-reveal className="mt-10 overflow-hidden rounded-2xl border border-white/10 bg-[#0B1224]">
        <div className="flex flex-wrap items-center gap-3 border-b border-white/10 px-5 py-3">
          <span className="rounded-md bg-red-500/15 px-2 py-0.5 text-xs font-semibold text-red-300">SEV-1</span>
          <span className="text-sm font-semibold">Failed checkout: paymentservice OOMKilled</span>
          <span className="font-mono text-xs text-[#94A3B8]">inc_0042</span>
          <span className="ml-auto rounded-md border border-amber-300/40 px-2 py-0.5 text-xs font-medium text-amber-200">Mô phỏng</span>
        </div>
        <ol className="flex flex-wrap gap-1.5 border-b border-white/10 px-5 py-3">
          {SIM_STAGES.map((name, i) => (
            <li key={name}>
              <button
                type="button"
                aria-current={i === stage ? "step" : undefined}
                onClick={() => setStage(i)}
                className={cn(
                  "flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors",
                  FOCUS,
                  i === stage ? "bg-[#2563EB] text-white" : "bg-white/5 text-[#94A3B8] hover:text-white",
                )}
              >
                {i < stage ? <CheckIcon className="size-3.5 text-emerald-300" aria-hidden /> : <span>{i + 1}</span>}
                {name}
              </button>
            </li>
          ))}
        </ol>

        <div key={stage} aria-live="polite" className="min-h-72 animate-in space-y-3 p-5 fade-in slide-in-from-bottom-2 duration-500 motion-reduce:animate-none sm:p-7">
          {stage === 0 ? (
            <>
              <p className="text-sm text-[#CBD5E1]">{SIM_ALERTS.length} alert liên quan được gom thành 1 incident.</p>
              {SIM_ALERTS.map((a) => (
                <div key={a} className={cn(PANEL, "font-mono text-sm")}>{a}</div>
              ))}
            </>
          ) : null}
          {stage === 1 ? (
            <>
              <p className="text-sm text-[#CBD5E1]">Investigator chỉ gọi tool đọc dữ liệu, không thay đổi hệ thống.</p>
              {SIM_TOOLS.map((t) => (
                <div key={t} className={cn(PANEL, "flex flex-wrap justify-between gap-2 font-mono text-sm")}>
                  <span>{t}</span>
                  <span className="text-emerald-300">chỉ đọc</span>
                </div>
              ))}
              <div className={cn(PANEL, "text-sm")}>
                Root cause: <b>paymentservice</b>, fault type <b>mem</b>. Đường lan truyền: paymentservice → checkoutservice → frontend.
              </div>
            </>
          ) : null}
          {stage === 2 ? (
            <>
              <p className="text-sm text-[#CBD5E1]">Verifier kiểm chứng từng bằng chứng theo ID. Grounding 100%.</p>
              {SIM_EVIDENCE.map((e) => (
                <div key={e.id} className={cn(PANEL, "flex flex-wrap items-center gap-3 text-sm")}>
                  <span className="rounded bg-[#2563EB]/25 px-2 py-0.5 font-mono text-xs text-[#BFDBFE]">{e.id}</span>
                  <span className="text-xs text-[#94A3B8]">{e.source}</span>
                  <span>{e.text}</span>
                </div>
              ))}
            </>
          ) : null}
          {stage === 3 ? (
            <>
              <p className="text-sm text-[#CBD5E1]">Agent tạo đề xuất nháp; {REQUESTER} kiểm tra rồi gửi duyệt.</p>
              <div className={cn(PANEL, "font-mono text-sm")}>rollout_restart paymentservice (namespace boutique)</div>
              <dl className="grid gap-3 text-sm sm:grid-cols-3">
                {[
                  ["Dry-run", "Đạt trước khi cho gửi duyệt"],
                  ["Blast radius", "Deployment paymentservice"],
                  ["Hạn duyệt", "15 phút từ lúc gửi"],
                ].map(([k, v]) => (
                  <div key={k} className={PANEL}>
                    <dt className="text-xs text-[#94A3B8]">{k}</dt>
                    <dd className="mt-1">{v}</dd>
                  </div>
                ))}
              </dl>
            </>
          ) : null}
          {stage === last ? (
            <>
              <p className="text-sm text-[#CBD5E1]">{REQUESTER} đã gửi duyệt. Chọn tài khoản bấm Duyệt để xem Policy phản hồi.</p>
              <div className="flex flex-wrap gap-2">
                {APPROVERS.map((who) => (
                  <button key={who} type="button" disabled={decision?.ok} onClick={() => setDecision({ ...decide(who), by: who })} className={cn(BTN_ON_DARK, "h-10 disabled:opacity-40")}>
                    Duyệt bằng {who}
                  </button>
                ))}
              </div>
              {decision ? (
                <div role="status" className={cn("flex gap-3 rounded-xl border px-4 py-3 text-sm", decision.ok ? "border-emerald-400/40 bg-emerald-400/10" : "border-red-400/40 bg-red-400/10")}>
                  {decision.ok ? <CheckIcon className="size-5 shrink-0 text-emerald-300" aria-hidden /> : <XCircleIcon className="size-5 shrink-0 text-red-300" aria-hidden />}
                  <div>
                    <div className="font-mono text-xs">
                      {decision.by}: {decision.status} {decision.code}
                    </div>
                    <div className="mt-1">{decision.message}</div>
                    <div className="mt-1 text-xs text-[#94A3B8]">Lần bấm này được ghi vào nhật ký audit.</div>
                  </div>
                </div>
              ) : null}
            </>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-3 border-t border-white/10 px-5 py-4">
          {stage < last ? (
            <button type="button" onClick={() => setStage(stage + 1)} className={cn(BTN_PRIMARY, "h-10")}>
              Bước tiếp theo
              <ArrowRightIcon className="size-4" aria-hidden />
            </button>
          ) : (
            <Link href="/login" className={cn(BTN_PRIMARY, "h-10")}>
              Thử trên hệ thống
              <ArrowRightIcon className="size-4" aria-hidden />
            </Link>
          )}
          <button type="button" onClick={reset} className={cn(BTN_ON_DARK, "h-10")}>
            <RotateCcwIcon className="size-4" aria-hidden />
            Xem lại
          </button>
        </div>
      </div>
    </Section>
  );
}
