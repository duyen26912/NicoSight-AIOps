"use client";

// Nút tạo sự cố cho giám khảo (F10, MVP-09). Backend: src/api/chaos.py.
// Giới hạn nằm ở backend (1 sự cố / lúc, 1 lần / 5 phút / tài khoản, tự xoá 10 phút, reset chỉ Team Lead);
// trang này chỉ hiển thị và chặn bấm cho đỡ lỗi. NEXT_PUBLIC_USE_MOCKS=1 → dùng web/lib/mocks.
import {
  AlertTriangleIcon,
  ChevronRightIcon,
  ClockIcon,
  CloudOffIcon,
  FlaskConicalIcon,
  LoaderCircleIcon,
  RefreshCwIcon,
  RotateCcwIcon,
  SearchIcon,
  SearchXIcon,
  TimerIcon,
  XIcon,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { toApiError } from "@/app/incidents/[id]/detail-api";
import { useLoginRedirect } from "@/app/incidents/[id]/hooks";
import { BADGE_BASE } from "@/components/incident-badges";
import { PageHeader } from "@/components/page-header";
import { PageTourButton } from "@/components/page-tour-button";
import { usePageTour } from "@/components/product-tour";
import { StatCard } from "@/components/stat-card";
import { EmptyTableRow } from "@/components/states/empty-state";
import { ErrorBanner } from "@/components/states/error-state";
import {
  AlertDialog,
  AlertDialogAction,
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
import { TablePagination, usePagination } from "@/components/table-pagination";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, ApiError } from "@/lib/api";
import { MetaLine, UpdateStatus } from "@/components/update-status";
import { usePollInterval } from "@/lib/live-updates";
import { mocks } from "@/lib/mocks";
import type { ChaosRun, ChaosScenario, ChaosStatus, ScenarioId, User } from "@/lib/types";
import { cn } from "@/lib/utils";

import { ScenarioDrawer } from "./scenario-drawer";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";
/** Trạng thái thí nghiệm đổi nhanh và WebSocket không báo chaos → poll 3 s; dừng khi Pause (lib/live-updates.tsx). */
const POLL_MS = 3000;
/** Số kịch bản mỗi trang (như màn Incidents). */
const PAGE_SIZE = 10;

const FAULT_LABEL: Record<string, string> = {
  mem: "Bộ nhớ",
  cpu: "CPU",
  delay: "Độ trễ mạng",
  loss: "Mất gói / mất kết nối",
  pod_failure: "Pod hỏng",
};

const ALL = "all";
type StateFilter = typeof ALL | "running" | "ready";
const STATE_LABEL: Record<StateFilter, string> = { all: "Tất cả", running: "Đang chạy", ready: "Sẵn sàng" };

function secondsUntil(iso: string | null | undefined, now: number): number {
  if (!iso || !now) return 0;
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

type Confirm = { kind: "inject"; scenario: ChaosScenario } | { kind: "reset" } | null;

function FilterSelect({
  id,
  label,
  value,
  onChange,
  items,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  items: Record<string, string>;
}) {
  return (
    <div className="flex min-w-40 flex-1 flex-col gap-1.5 sm:max-w-56">
      <Label htmlFor={id} className="text-xs font-normal text-muted-foreground">
        {label}
      </Label>
      <Select value={value} onValueChange={(v) => v && onChange(v)} items={items}>
        <SelectTrigger id={id} className="w-full bg-card">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {Object.entries(items).map(([k, v]) => (
            <SelectItem key={k} value={k}>
              {v}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export default function ChaosPage() {
  const [scenarios, setScenarios] = useState<ChaosScenario[]>(USE_MOCKS ? mocks.chaosScenarios : []);
  const [scenariosLoaded, setScenariosLoaded] = useState(USE_MOCKS);
  const [status, setStatus] = useState<ChaosStatus | null>(USE_MOCKS ? mocks.chaosStatus : null);
  const [me, setMe] = useState<User | null>(USE_MOCKS ? mocks.me.lead1 : null);
  // Hai loại lỗi tách riêng (spec F7): lỗi TẢI (poll / danh sách kịch bản) → banner có mã + Thử lại + dữ liệu cũ;
  // lỗi THAO TÁC (tạo sự cố / reset) → thông báo đóng được như cũ.
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [fetching, setFetching] = useState(false);
  const toLogin = useLoginRedirect();
  const [busy, setBusy] = useState<ScenarioId | "reset" | null>(null);
  // 0 = chưa mount: SSR và lần render đầu ở client giống nhau (đồng hồ chỉ chạy ở client, tránh lệch hydration).
  const [now, setNow] = useState(0);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [confirm, setConfirmState] = useState<Confirm>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [fault, setFault] = useState<string>(ALL);
  const [target, setTarget] = useState<string>(ALL);
  const [stateFilter, setStateFilter] = useState<StateFilter>(ALL);
  const [detail, setDetail] = useState<ChaosScenario | null>(null); // drawer chi tiết kịch bản (G5-36)
  const searchRef = useRef<HTMLInputElement>(null);

  const onLoadError = useCallback(
    (e: unknown) => {
      const err = toApiError(e);
      if (err.status === 401) toLogin(); // phiên hết hạn → về /login như các trang khác
      setLoadError(err);
    },
    [toLogin],
  );

  const loadStatus = useCallback(async () => {
    setFetching(true);
    try {
      setStatus(await api<ChaosStatus>("/chaos"));
      setUpdatedAt(new Date());
      setLoadError(null);
    } catch (e) {
      onLoadError(e);
    } finally {
      setFetching(false);
    }
  }, [onLoadError]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await loadStatus();
    setRefreshing(false);
  }, [loadStatus]);

  // Danh sách kịch bản tải một lần; lỗi giữ riêng để bảng có nút "Tải lại" (poll trạng thái thành công không xoá nó).
  const [scenariosError, setScenariosError] = useState<ApiError | null>(null);
  const loadScenarios = useCallback(() => {
    api<ChaosScenario[]>("/chaos/scenarios")
      .then((list) => {
        setScenarios(list);
        setScenariosError(null);
      })
      .catch((e) => {
        onLoadError(e);
        setScenariosError(toApiError(e));
      })
      .finally(() => setScenariosLoaded(true));
  }, [onLoadError]);

  useEffect(() => {
    if (USE_MOCKS) return; // state đã khởi tạo từ mock
    const first = setTimeout(() => {
      loadScenarios();
      void loadStatus();
    }, 0);
    api<User>("/auth/me").then(setMe).catch(() => setMe(null));
    return () => clearTimeout(first);
  }, [loadStatus, loadScenarios]);

  // Poll trạng thái; Pause → không gửi request định kỳ; bật lại → tải ngay một lượt.
  const pollMs = usePollInterval(POLL_MS, { realtime: false });
  const resumed = useRef(false);
  useEffect(() => {
    if (USE_MOCKS || pollMs === null) {
      resumed.current = pollMs === null;
      return;
    }
    const first = resumed.current ? setTimeout(() => void loadStatus(), 0) : null;
    resumed.current = false;
    const poll = setInterval(() => {
      if (document.visibilityState === "visible") void loadStatus();
    }, pollMs);
    return () => {
      if (first) clearTimeout(first);
      clearInterval(poll);
    };
  }, [loadStatus, pollMs]);

  useEffect(() => {
    const first = setTimeout(() => setNow(Date.now()), 0);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      clearTimeout(first);
      clearInterval(tick);
    };
  }, []);

  // Phím "/" để tìm nhanh (như gợi ý trong ô tìm kiếm).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.key !== "/" || e.metaKey || e.ctrlKey || el?.closest("input, textarea, [contenteditable=true]")) return;
      e.preventDefault();
      searchRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const active = status?.active ?? null;
  const activeLeft = secondsUntil(active?.expires_at, now);
  const running = active !== null && activeLeft > 0;
  const finished = running && active?.status === "finished";
  // Sự cố tạo bằng `make chaos-*` (backend đọc từ cluster): cũng khoá nút tạo.
  const external = status?.external ?? [];
  const cooldownLeft = secondsUntil(status?.cooldown_until, now);
  const blocked = running || external.length > 0 || cooldownLeft > 0;
  const activeTitle = active ? (scenarios.find((s) => s.id === active.scenario)?.title ?? active.scenario) : null;

  const faultItems = useMemo(
    () => ({
      [ALL]: "Tất cả",
      ...Object.fromEntries([...new Set(scenarios.map((s) => s.fault_type))].map((f) => [f, FAULT_LABEL[f] ?? f])),
    }),
    [scenarios],
  );
  const targetItems = useMemo(
    () => ({ [ALL]: "Tất cả", ...Object.fromEntries([...new Set(scenarios.map((s) => s.target))].sort().map((t) => [t, t])) }),
    [scenarios],
  );

  const isRunning = (s: ChaosScenario) => running && active?.scenario === s.id;
  const q = query.trim().toLowerCase();
  const filtered = scenarios.filter(
    (s) =>
      (fault === ALL || s.fault_type === fault) &&
      (target === ALL || s.target === target) &&
      (stateFilter === ALL || (stateFilter === "running") === isRunning(s)) &&
      (!q || [s.id, s.title, s.target, s.description].some((v) => v.toLowerCase().includes(q))),
  );
  const hasFilter = q !== "" || fault !== ALL || target !== ALL || stateFilter !== ALL;
  // Đổi bộ lọc → về trang 1 (usePagination đặt lại lúc render).
  const { pageRows, ...pager } = usePagination(filtered, PAGE_SIZE, JSON.stringify([q, fault, target, stateFilter]));
  const clearFilters = () => {
    setQuery("");
    setFault(ALL);
    setTarget(ALL);
    setStateFilter(ALL);
  };

  async function inject(s: ChaosScenario) {
    setBusy(s.id);
    setError(null);
    try {
      if (USE_MOCKS) {
        const t = Date.now();
        const run: ChaosRun = {
          id: "ch_mock", scenario: s.id, target: s.target, fault_type: s.fault_type, started_by: me?.username ?? "?",
          started_at: new Date(t).toISOString(), expires_at: new Date(t + 600_000).toISOString(), status: "running",
        };
        setStatus({ active: run, cooldown_until: new Date(t + 300_000).toISOString(), external: [] });
      } else {
        await api<ChaosRun>("/chaos", { method: "POST", body: JSON.stringify({ scenario: s.id }) });
        await loadStatus(); // chỉ gọi khi không dùng mock
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function reset() {
    setBusy("reset");
    setError(null);
    try {
      setStatus(USE_MOCKS ? { active: null, cooldown_until: null, external: [] } : await api<ChaosStatus>("/chaos/reset", { method: "POST" }));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  // Giữ nội dung hộp thoại trong lúc đóng (animation) — chỉ đổi cờ mở.
  function setConfirm(c: Confirm) {
    if (c) setConfirmState(c);
    setConfirmOpen(c !== null);
  }

  function onConfirm() {
    const c = confirm;
    setConfirmOpen(false);
    if (c?.kind === "inject") void inject(c.scenario);
    if (c?.kind === "reset") void reset();
  }

  const loading = !scenariosLoaded;
  usePageTour("chaos", !loading);

  // Badge trạng thái (dòng bảng + header drawer) và nút tạo sự cố (chỉ trong drawer chi tiết, G5-36).
  const statusBadge = (s: ChaosScenario) =>
    isRunning(s) ? (
      <Badge variant="outline" className={cn(BADGE_BASE, "border-progress/30 bg-progress/10 text-progress")}>
        <span className="size-1.5 shrink-0 rounded-full bg-progress" aria-hidden />
        {finished ? "Đã kết thúc, chờ dọn" : "Đang chạy"}
        <TimerIcon className="ml-1" aria-hidden />
        <span className="font-mono tabular-nums">{mmss(activeLeft)}</span>
      </Badge>
    ) : blocked ? (
      <Badge variant="outline" className={cn(BADGE_BASE, "border-border bg-muted text-muted-foreground")}>
        Tạm khoá
      </Badge>
    ) : (
      <Badge variant="outline" className={cn(BADGE_BASE, "border-success/30 bg-success/10 text-success")}>
        Sẵn sàng
      </Badge>
    );
  const injectButton = (s: ChaosScenario) => (
    <Button
      size="sm"
      variant={blocked ? "outline" : "default"}
      onClick={() => setConfirm({ kind: "inject", scenario: s })}
      disabled={blocked || busy !== null}
    >
      {busy === s.id ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <FlaskConicalIcon aria-hidden />}
      {busy === s.id ? "Đang tạo…" : "Tạo sự cố"}
    </Button>
  );

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      {/* Từ xl cụm thao tác rộng bằng một thẻ trạng thái (1/4 hàng trừ 12px khe) để thẳng cột với thẻ "Kịch bản", như Chi phí LLM.
          Không hẹp hơn nội dung nên chữ trên nút không bị cắt khi mở sidebar. */}
      <PageHeader
        className="xl:[&>div:last-child]:w-[calc(25%-0.75rem)] xl:[&>div:last-child]:min-w-max xl:[&>div:last-child]:flex-nowrap"
        title="Tạo sự cố"
        description={
          <MetaLine>
            <UpdateStatus pollMs={pollMs} updatedAt={updatedAt} fetching={fetching && status !== null} />
          </MetaLine>
        }
        actions={
          <>
            <Button variant="outline" size="lg" className="bg-card xl:flex-1" onClick={() => void refresh()} disabled={USE_MOCKS || refreshing}>
              <RefreshCwIcon className={cn(refreshing && "animate-spin")} aria-hidden />
              Làm mới
            </Button>
            {me?.role === "lead" && (
              <Button data-tour="chaos-reset" variant="destructive" size="lg" className="xl:flex-1" onClick={() => setConfirm({ kind: "reset" })} disabled={busy !== null}>
                {busy === "reset" ? <LoaderCircleIcon className="animate-spin" aria-hidden /> : <RotateCcwIcon aria-hidden />}
                {busy === "reset" ? "Đang khôi phục…" : "Khôi phục"}
              </Button>
            )}
            <PageTourButton tour="chaos" />
          </>
        }
      />

      {loadError ? (
        <ErrorBanner
          error={loadError}
          what="trạng thái chaos"
          staleSince={updatedAt}
          hasData={status !== null}
          onRetry={() => void refresh()}
          retrying={refreshing}
        />
      ) : null}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive"
        >
          <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span className="flex-1">{error}</span>
          <Button variant="ghost" size="icon-xs" aria-label="Đóng thông báo" onClick={() => setError(null)}>
            <XIcon />
          </Button>
        </div>
      )}

      <section aria-label="Trạng thái chaos" data-tour="chaos-status" className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label="Sự cố đang chạy"
          icon={AlertTriangleIcon}
          tone="critical"
          note={running ? `Trên ${active?.target}` : external.length > 0 ? "Tạo ngoài dashboard" : "Không có sự cố nào"}
          loading={!status && !loadError}
          value={(running ? 1 : 0) + external.length}
          valueClassName={cn((running || external.length > 0) && "text-critical")}
          hint={`Số sự cố giả lập đang tác động lên hệ thống thử nghiệm.${
            running
              ? ` Đang chạy: ${activeTitle} trên ${active?.target}${finished ? ", lỗi đã kết thúc, chờ dọn" : ""}.`
              : external.length > 0
                ? ` Tạo ngoài dashboard: ${external.join(", ")}.`
                : ""
          }`}
        />
        <StatCard
          label="Tự xoá sau"
          icon={TimerIcon}
          tone="high"
          note={running && active ? `Tạo bởi ${active.started_by}` : "Mỗi sự cố tối đa 10 phút"}
          loading={!status && !loadError}
          value={<span className="font-mono">{running ? mmss(activeLeft) : "—"}</span>}
          hint={`Thời gian còn lại trước khi sự cố đang chạy tự được xoá (mỗi sự cố tối đa 10 phút).${
            running && active ? ` Tạo bởi ${active.started_by} lúc ${new Date(active.started_at).toLocaleTimeString()}.` : ""
          }`}
        />
        <StatCard
          label="Lượt tạo tiếp theo"
          icon={ClockIcon}
          tone="success"
          note={cooldownLeft > 0 ? "Chờ hết thời gian để tạo" : "Mỗi người 1 lần / 5 phút"}
          loading={!status && !loadError}
          value={
            cooldownLeft > 0 ? (
              <span className="font-mono">{mmss(cooldownLeft)}</span>
            ) : (
              <span className="inline-flex items-center gap-2 rounded-full bg-success/10 px-3 py-1.5 align-middle text-base leading-5 font-semibold tracking-normal text-success">
                <span className="size-2 rounded-full bg-success" aria-hidden />
                Sẵn sàng
              </span>
            )
          }
          hint="Thời gian bạn phải chờ trước khi tạo sự cố tiếp theo. Mỗi tài khoản được tạo 1 lần trong 5 phút."
        />
        <StatCard
          label="Kịch bản"
          icon={FlaskConicalIcon}
          tone="info"
          note={`${Object.keys(faultItems).length - 1} loại lỗi`}
          loading={loading}
          value={scenarios.length}
          hint={`Số kịch bản sự cố giả lập có sẵn, thuộc ${Object.keys(faultItems).length - 1} loại lỗi trong namespace boutique.`}
        />
      </section>

      <Card className="gap-0 py-0">
        <CardHeader className="border-b py-4 has-data-[slot=card-action]:grid-cols-1 sm:has-data-[slot=card-action]:grid-cols-[1fr_auto] md:px-6">
          <CardTitle className="text-lg font-semibold">
            Kịch bản{" "}
            <span className="ml-1 text-sm font-normal text-muted-foreground tabular-nums">
              {filtered.length} / {scenarios.length}
            </span>
          </CardTitle>
          <CardDescription>
            Tạo lỗi thử trên Online Boutique. Mỗi lúc 1 sự cố, tự xoá sau 10 phút.
          </CardDescription>
          <CardAction className="col-start-1 row-span-1 row-start-3 w-full justify-self-stretch sm:col-start-2 sm:row-span-2 sm:row-start-1 sm:w-80">
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input
                ref={searchRef}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tên kịch bản, service, mô tả…"
                aria-label="Tìm kịch bản"
                className="h-9 bg-card pr-9 pl-9"
              />
              <kbd className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 rounded border bg-muted px-1.5 font-mono text-xs text-muted-foreground">
                /
              </kbd>
            </div>
          </CardAction>
        </CardHeader>

        <div data-tour="chaos-filters" className="flex flex-wrap items-end gap-3 border-b px-4 py-4 md:px-6">
          <FilterSelect id="filter-fault" label="Loại lỗi" value={fault} onChange={setFault} items={faultItems} />
          <FilterSelect id="filter-target" label="Service" value={target} onChange={setTarget} items={targetItems} />
          <FilterSelect
            id="filter-state"
            label="Trạng thái"
            value={stateFilter}
            onChange={(v) => setStateFilter(v as StateFilter)}
            items={STATE_LABEL}
          />
          <Button variant="ghost" className="h-9 text-muted-foreground" onClick={clearFilters} disabled={!hasFilter}>
            <XIcon aria-hidden />
            Xoá bộ lọc
          </Button>
        </div>

        <div data-tour="chaos-table">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              {["Kịch bản", "Service đích", "Loại lỗi", "Mô tả", "Trạng thái", ""].map((h, i) => (
                <TableHead
                  key={h || i}
                  className={cn(
                    "h-11 text-xs font-semibold tracking-wide text-muted-foreground uppercase first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6",
                    h === "Mô tả" && "hidden lg:table-cell",
                    i === 5 && "text-right",
                  )}
                >
                  {h || <span className="sr-only">Thao tác</span>}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              Array.from({ length: 4 }, (_, i) => (
                <TableRow key={i} className="hover:bg-transparent">
                  <TableCell colSpan={6} className="px-4 py-3 md:px-6">
                    <Skeleton className="h-9 w-full" />
                  </TableCell>
                </TableRow>
              ))
            ) : filtered.length === 0 ? (
              scenarios.length ? (
                <EmptyTableRow
                  colSpan={6}
                  icon={SearchXIcon}
                  className="py-12"
                  action={
                    hasFilter ? (
                      <Button variant="outline" size="sm" onClick={clearFilters}>
                        Xoá bộ lọc
                      </Button>
                    ) : null
                  }
                >
                  Không có kịch bản nào khớp bộ lọc.
                </EmptyTableRow>
              ) : scenariosError ? (
                <EmptyTableRow
                  colSpan={6}
                  icon={CloudOffIcon}
                  className="py-12"
                  action={
                    <Button variant="outline" size="sm" onClick={loadScenarios}>
                      <RefreshCwIcon aria-hidden />
                      Tải lại danh sách
                    </Button>
                  }
                >
                  Không tải được danh sách kịch bản ({scenariosError.code}).
                </EmptyTableRow>
              ) : (
                <EmptyTableRow colSpan={6} icon={FlaskConicalIcon} className="py-12">
                  Chưa có kịch bản nào.
                </EmptyTableRow>
              )
            ) : (
              pageRows.map((s) => {
                const isActive = isRunning(s);
                return (
                  <TableRow
                    key={s.id}
                    data-state={isActive ? "selected" : undefined}
                    className="cursor-pointer data-[state=selected]:bg-primary/5"
                    onClick={() => setDetail(s)}
                    onKeyDown={(e) => {
                      if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                        e.preventDefault();
                        setDetail(s);
                      }
                    }}
                    tabIndex={0}
                    aria-label={`Xem chi tiết kịch bản ${s.title}`}
                  >
                    <TableCell className="py-3 pl-4 md:pl-6">
                      <div className="font-medium text-foreground">{s.title}</div>
                      <div className="font-mono text-xs text-muted-foreground">{s.id}</div>
                      {s.kind === "deploy" && (
                        <Badge variant="outline" className="mt-1">Deploy thật</Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      <span className="rounded-md bg-muted px-2 py-1 font-mono text-xs">{s.target}</span>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline">{FAULT_LABEL[s.fault_type] ?? s.fault_type}</Badge>
                    </TableCell>
                    <TableCell className="hidden max-w-96 whitespace-normal text-muted-foreground lg:table-cell">{s.description}</TableCell>
                    <TableCell>{statusBadge(s)}</TableCell>
                    {/* G5-36: dòng chỉ mở drawer chi tiết; "Tạo sự cố" nằm trong drawer để đọc kịch bản trước khi tạo. */}
                    <TableCell className="pr-4 text-right md:pr-6">
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Xem chi tiết ${s.title}`}
                        tabIndex={-1}
                        onClick={(e) => {
                          e.stopPropagation();
                          setDetail(s);
                        }}
                      >
                        <ChevronRightIcon aria-hidden />
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
        </div>

        {filtered.length > 0 ? (
          <TablePagination {...pager} shown={pageRows.length} unit="kịch bản">
            {blocked ? (
              <span className="ml-4 text-xs">
                {running
                  ? "Đang có sự cố chạy — chờ tự xoá hoặc Team Lead reset."
                  : external.length > 0
                    ? "Có sự cố tạo ngoài dashboard (make chaos-*) — xoá bằng make chaos-clear hoặc Team Lead reset."
                    : "Đang trong thời gian chờ của tài khoản."}
              </span>
            ) : null}
          </TablePagination>
        ) : null}
      </Card>

      <ScenarioDrawer
        scenario={detail}
        faultLabel={(f) => FAULT_LABEL[f] ?? f}
        status={detail ? statusBadge(detail) : null}
        action={detail ? injectButton(detail) : null}
        onClose={() => setDetail(null)}
      />

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogMedia className={confirm?.kind === "reset" ? "bg-destructive/10 text-destructive" : "bg-primary/10 text-primary"}>
              {confirm?.kind === "reset" ? <RotateCcwIcon /> : <FlaskConicalIcon />}
            </AlertDialogMedia>
            <AlertDialogTitle>{confirm?.kind === "reset" ? "Khôi phục môi trường?" : "Tạo sự cố?"}</AlertDialogTitle>
            <AlertDialogDescription>
              {confirm?.kind === "inject"
                ? confirm.scenario.kind === "deploy"
                  ? `Deploy cấu hình lỗi "${confirm.scenario.title}" lên ${confirm.scenario.target}? Deployment thật bị đổi, tự hoàn tác sau 10 phút.`
                  : `Tạo sự cố "${confirm.scenario.title}" trên ${confirm.scenario.target}? Sự cố tự xoá sau 10 phút.`
                : "Xoá mọi sự cố đang chạy trong namespace boutique?"}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Huỷ</AlertDialogCancel>
            <AlertDialogAction variant={confirm?.kind === "reset" ? "destructive" : "default"} onClick={onConfirm}>
              {confirm?.kind === "reset" ? "Khôi phục" : "Tạo sự cố"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </main>
  );
}
