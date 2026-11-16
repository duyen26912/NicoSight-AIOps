"use client";

// Nút tạo sự cố cho giám khảo (F10, MVP-09). Backend: src/api/chaos.py.
// Giới hạn nằm ở backend (1 sự cố / lúc, 1 lần / 5 phút / tài khoản, tự xoá 10 phút, reset chỉ Team Lead);
// trang này chỉ hiển thị và chặn bấm cho đỡ lỗi. NEXT_PUBLIC_USE_MOCKS=1 → dùng web/lib/mocks.
import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";
import type { ChaosRun, ChaosScenario, ChaosStatus, ScenarioId, User } from "@/lib/types";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";
const POLL_MS = 3000;

const FAULT_LABEL: Record<string, string> = {
  mem: "Bộ nhớ",
  cpu: "CPU",
  delay: "Độ trễ mạng",
  loss: "Mất gói / mất kết nối",
  pod_failure: "Pod hỏng",
};

function secondsUntil(iso: string | null | undefined, now: number): number {
  if (!iso) return 0;
  return Math.max(0, Math.ceil((new Date(iso).getTime() - now) / 1000));
}

function mmss(total: number): string {
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === "NOT_IMPLEMENTED") return "Đăng nhập chưa sẵn sàng (MVP-05).";
    if (e.code === "UNAUTHENTICATED") return "Bạn cần đăng nhập.";
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export default function ChaosPage() {
  const [scenarios, setScenarios] = useState<ChaosScenario[]>(USE_MOCKS ? mocks.chaosScenarios : []);
  const [status, setStatus] = useState<ChaosStatus | null>(USE_MOCKS ? mocks.chaosStatus : null);
  const [me, setMe] = useState<User | null>(USE_MOCKS ? mocks.me.lead1 : null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<ScenarioId | "reset" | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const refresh = useCallback(async () => {
    try {
      setStatus(await api<ChaosStatus>("/chaos"));
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    if (USE_MOCKS) return; // state đã khởi tạo từ mock
    api<ChaosScenario[]>("/chaos/scenarios").then(setScenarios).catch((e) => setError(errorText(e)));
    api<User>("/auth/me").then(setMe).catch(() => setMe(null));
    const load = () => api<ChaosStatus>("/chaos").then(setStatus).catch((e) => setError(errorText(e)));
    load();
    const poll = setInterval(load, POLL_MS);
    return () => clearInterval(poll);
  }, []);

  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, []);

  const active = status?.active ?? null;
  const activeLeft = secondsUntil(active?.expires_at, now);
  const cooldownLeft = secondsUntil(status?.cooldown_until, now);
  const blocked = (active !== null && activeLeft > 0) || cooldownLeft > 0;

  async function inject(s: ChaosScenario) {
    if (!window.confirm(`Tạo sự cố "${s.title}" trên ${s.target}? Sự cố tự xoá sau 10 phút.`)) return;
    setBusy(s.id);
    setError(null);
    try {
      if (USE_MOCKS) {
        const t = now;
        const run: ChaosRun = {
          id: "ch_mock", scenario: s.id, target: s.target, fault_type: s.fault_type, started_by: me?.username ?? "?",
          started_at: new Date(t).toISOString(), expires_at: new Date(t + 600_000).toISOString(), status: "running",
        };
        setStatus({ active: run, cooldown_until: new Date(t + 300_000).toISOString() });
      } else {
        await api<ChaosRun>("/chaos", { method: "POST", body: JSON.stringify({ scenario: s.id }) });
        await refresh(); // chỉ gọi khi không dùng mock
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function reset() {
    if (!window.confirm("Xoá mọi sự cố đang chạy trong namespace boutique?")) return;
    setBusy("reset");
    setError(null);
    try {
      setStatus(USE_MOCKS ? { active: null, cooldown_until: null } : await api<ChaosStatus>("/chaos/reset", { method: "POST" }));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className="mx-auto w-full max-w-5xl p-4 sm:p-6">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Tạo sự cố</h1>
          <p className="text-sm text-gray-500">
            Tiêm 1 trong 7 kịch bản vào Online Boutique (namespace boutique). Mỗi lúc 1 sự cố, mỗi tài khoản 1 lần / 5
            phút, tự xoá sau 10 phút.
          </p>
        </div>
        {me?.role === "lead" && (
          <button
            onClick={reset}
            disabled={busy !== null}
            className="rounded-md border border-red-600 px-3 py-2 text-sm font-medium text-red-600 hover:bg-red-50 disabled:opacity-50 dark:hover:bg-red-950"
          >
            {busy === "reset" ? "Đang reset…" : "Reset môi trường"}
          </button>
        )}
      </header>

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
          {error}
        </div>
      )}

      <section className="mb-6 rounded-lg border border-gray-200 p-4 dark:border-gray-800">
        {active && activeLeft > 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-sm text-gray-500">Đang chạy</div>
              <div className="font-medium">
                {scenarios.find((s) => s.id === active.scenario)?.title ?? active.scenario} — {active.target}
              </div>
              <div className="text-sm text-gray-500">
                bởi {active.started_by} lúc {new Date(active.started_at).toLocaleTimeString()}
              </div>
            </div>
            <div className="text-right">
              <div className="text-sm text-gray-500">Tự xoá sau</div>
              <div className="font-mono text-2xl tabular-nums">{mmss(activeLeft)}</div>
            </div>
          </div>
        ) : (
          <div className="text-sm text-gray-500">Không có sự cố nào đang chạy.</div>
        )}
        {cooldownLeft > 0 && (
          <div className="mt-2 text-sm text-amber-700 dark:text-amber-400">
            Tài khoản của bạn được tạo sự cố tiếp sau <span className="font-mono tabular-nums">{mmss(cooldownLeft)}</span>.
          </div>
        )}
      </section>

      <ul className="grid gap-3 sm:grid-cols-2">
        {scenarios.map((s) => (
          <li key={s.id} className="flex flex-col justify-between gap-3 rounded-lg border border-gray-200 p-4 dark:border-gray-800">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-medium">{s.title}</h2>
                <span className="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-300">
                  {FAULT_LABEL[s.fault_type] ?? s.fault_type}
                </span>
              </div>
              <div className="mt-1 font-mono text-xs text-gray-500">{s.target}</div>
              <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">{s.description}</p>
            </div>
            <button
              onClick={() => inject(s)}
              disabled={blocked || busy !== null}
              className="self-start rounded-md bg-gray-900 px-3 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-gray-100 dark:text-gray-900 dark:hover:bg-gray-300"
            >
              {busy === s.id ? "Đang tạo…" : "Tạo sự cố"}
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
