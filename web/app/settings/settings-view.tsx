"use client";

// Trang Cài đặt — chỉ các mục có tác dụng thật:
// - Tài khoản: thông tin đăng nhập (GET /auth/me qua useAuth), đăng xuất.
// - Giao diện: sáng / tối / hệ thống, màu chủ đạo xanh / đen / cam, thu gọn sidebar (useSidebar, lưu cookie).
// - Hệ thống: phiên bản đang chạy để kiểm nhanh CD (G4-18). Backend và giao diện build cùng commit, deploy cùng tag
//   (ci.yml, deploy.yml) nên gộp một dòng "Phiên bản" (G5-36); chỉ khi hai bên khác commit (đang deploy dở) mới hiện
//   riêng phiên bản giao diện kèm cảnh báo. Trợ lý AI: LangGraph, model LLM, model embedding (GET /api/v1/status).
// - Công cụ giám sát (G4-23): URL Prometheus / Grafana / Jaeger / Alertmanager cho nút mở công cụ ở bằng chứng
//   (GET/PUT /api/v1/settings/monitoring, lưu DB của cụm). Mọi người xem; chỉ Team Lead sửa (backend chặn + audit).
// - Shop demo: URL trang chủ Online Boutique cho nút mở shop trên top bar và drawer chaos (cùng API / khoá với công cụ
//   giám sát, thẻ riêng để giám khảo dễ thấy).
import {
  ActivityIcon,
  BookOpenIcon,
  CompassIcon,
  CircleUserIcon,
  LogOutIcon,
  ServerIcon,
  StoreIcon,
  SunIcon,
  TriangleAlertIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { DOCS_HREF } from "@/components/app-nav";
import { PageHeader } from "@/components/page-header";
import { useProductTour } from "@/components/product-tour";
import { useAccent, useThemeMode } from "@/components/theme-toggle";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useSidebar } from "@/components/ui/sidebar";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import { ROLE_LABEL, useAuth, USE_MOCKS } from "@/lib/auth";
import {
  checkMonitoringUrl,
  DEFAULT_NODEPORTS as DEFAULT_PORT,
  MONITORING_TOOL_LABEL,
  MONITORING_TOOLS,
  saveMonitoringSettings,
  SHOP_LABEL,
  SHOP_PUBLIC_EXAMPLE,
  urlField,
  useShopUrl,
  useMonitoringSettings,
  useMonitoringUrls,
} from "@/lib/monitoring-settings";
import { ACCENTS, THEME_MODES } from "@/lib/theme";
import type { LinkTarget, MonitoringSettings } from "@/lib/types";
import { cn } from "@/lib/utils";
import { commitMismatch, commitUrl, displayTag, formatDateTime, formatUptime, MOCK_RELEASE_VERSION, shortSha, type VersionInfo } from "@/lib/version";

interface AgentStatus {
  status: string;
  agent: string;
  /** G5-36; backend cũ không có. */
  langgraph_version?: string | null;
  llm_provider?: string;
  llm_model?: string;
  embedding_provider?: string;
  embedding_model?: string;
  /** Có OPENAI_API_KEY; không có thì agent chạy stub (mock), RAG tìm theo từ khoá. */
  llm_configured?: boolean;
}

/** Một thành phần của stack AI: nhãn xám + giá trị mono. */
function StackItem({ label, value }: { label: string; value: string }) {
  return (
    <span className="flex items-baseline justify-end gap-1.5">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="font-mono">{value}</span>
    </span>
  );
}

type Loaded<T> = { state: "loading" } | { state: "ok"; data: T } | { state: "error" };

// fetcher mặc định: backend qua /api/v1; phiên bản web lấy từ route /version của chính Next.
function useEndpoint<T>(path: string, mock: T, fetcher: (path: string) => Promise<T> = api<T>): Loaded<T> {
  const [value, setValue] = useState<Loaded<T>>(USE_MOCKS ? { state: "ok", data: mock } : { state: "loading" });
  useEffect(() => {
    if (USE_MOCKS) return;
    let alive = true;
    fetcher(path).then(
      (data) => alive && setValue({ state: "ok", data }),
      () => alive && setValue({ state: "error" }),
    );
    return () => {
      alive = false;
    };
  }, [path, fetcher]);
  return value;
}

async function fetchWebVersion(path: string): Promise<VersionInfo> {
  const res = await fetch(path, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json() as Promise<VersionInfo>;
}

const MOCK_VERSION: VersionInfo = { version: MOCK_RELEASE_VERSION, git_sha: "—", commit_date: null, env: "development", started_at: "" };

const ENV_BADGE: Record<string, string> = {
  production: "bg-success/15 text-success",
  testing: "bg-warning/15 text-warning",
};

// Một dòng phiên bản: [tag] · commit 7 ký tự (link GitHub) · ngày commit · thời gian chạy · [môi trường]
function VersionLine({ d }: { d: VersionInfo }) {
  const tag = displayTag(d.version);
  const sha = shortSha(d.git_sha);
  const url = commitUrl(d.git_sha);
  const committed = formatDateTime(d.commit_date);
  const uptime = formatUptime(d.started_at);
  return (
    <span className="flex flex-wrap items-center justify-end gap-x-2 gap-y-1">
      {tag ? <span className="font-mono">{tag}</span> : null}
      {sha && url ? (
        <a href={url} target="_blank" rel="noopener noreferrer" className="font-mono text-link" title={d.git_sha}>
          {sha}
        </a>
      ) : (
        <span className="font-mono text-muted-foreground">{d.git_sha}</span>
      )}
      {committed ? <span className="text-muted-foreground" title={`Ngày commit: ${d.commit_date}`}>{committed}</span> : null}
      {uptime ? <span className="text-muted-foreground" title={`Khởi động lúc ${formatDateTime(d.started_at) ?? d.started_at}`}>· chạy {uptime}</span> : null}
      <Badge variant="secondary" className={ENV_BADGE[d.env]}>{d.env}</Badge>
    </span>
  );
}

function Row({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-4 first:pt-0 last:pb-0">
      <div className="min-w-0">
        <p className="text-sm font-medium">{label}</p>
        {hint ? <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p> : null}
      </div>
      <div className="flex items-center gap-2 text-sm">{children}</div>
    </div>
  );
}

function Section({
  icon: Icon,
  title,
  description,
  className,
  children,
}: {
  icon: LucideIcon;
  title: string;
  description: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card className={className}>
      <CardHeader className="flex items-center gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary" aria-hidden>
          <Icon className="size-5" />
        </span>
        <div className="flex min-w-0 flex-col gap-(--title-gap)">
          <CardTitle className="text-base font-semibold">{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="divide-y">{children}</CardContent>
    </Card>
  );
}

function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn(
        "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        checked ? "bg-primary" : "bg-input",
      )}
    >
      <span className={cn("inline-block size-5 rounded-full shadow-sm transition-transform", checked ? "translate-x-5.5 bg-primary-foreground" : "translate-x-0.5 bg-white")} />
    </button>
  );
}

/** Chọn chế độ màu: thanh nền xám, mục đang chọn nổi lên nền thẻ. */
function ModePicker() {
  const [mode, setMode] = useThemeMode();
  return (
    <div role="radiogroup" aria-label="Chế độ màu" className="flex gap-1 rounded-xl bg-muted p-1">
      {THEME_MODES.map((m) => (
        <button
          key={m.value}
          type="button"
          role="radio"
          aria-checked={mode === m.value}
          onClick={() => setMode(m.value)}
          className={cn(
            "h-9 rounded-lg px-4 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
            mode === m.value ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {m.label}
        </button>
      ))}
    </div>
  );
}

/** Chọn màu chủ đạo: mỗi màu một chấm tròn, chấm đang chọn có viền đậm. */
function AccentPicker() {
  const [accent, setAccent] = useAccent();
  return (
    <div role="radiogroup" aria-label="Màu chủ đạo" className="flex gap-3">
      {ACCENTS.map((a) => (
        <button
          key={a.value}
          type="button"
          role="radio"
          aria-checked={accent === a.value}
          aria-label={a.label}
          title={a.label}
          onClick={() => setAccent(a.value)}
          className={cn(
            "size-11 rounded-full border-2 bg-card p-1 transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
            accent === a.value ? "border-foreground" : "border-border hover:border-muted-foreground",
          )}
        >
          <span className="block size-full rounded-full" style={{ backgroundColor: a.swatch }} aria-hidden />
        </button>
      ))}
    </div>
  );
}

function Value<T>({ v, render }: { v: Loaded<T>; render: (d: T) => ReactNode }) {
  if (v.state === "loading") return <Skeleton className="h-5 w-28" />;
  if (v.state === "error") return <span className="text-muted-foreground">Không lấy được</span>;
  return <>{render(v.data)}</>;
}

export function SettingsView() {
  const { user, loading, logout } = useAuth();
  const { open, setOpen, isMobile } = useSidebar();
  const { restartAll: restartTours } = useProductTour();
  const version = useEndpoint<VersionInfo>("/version", MOCK_VERSION);
  const webVersion = useEndpoint<VersionInfo>("/version", MOCK_VERSION, fetchWebVersion);
  const mismatch = version.state === "ok" && webVersion.state === "ok" && commitMismatch(version.data, webVersion.data);
  const agent = useEndpoint<AgentStatus>("/status", {
    status: "ready",
    agent: "LangGraph Agent (mock)",
    langgraph_version: "1.2.24",
    llm_provider: "openai",
    llm_model: "gpt-6-luna",
    embedding_provider: "openai",
    embedding_model: "text-embedding-3-small",
    llm_configured: false,
  });

  return (
    <main className="flex-1 space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader title="Cài đặt" description="Tài khoản, giao diện và thông tin hệ thống" />

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Hàng 1: Tài khoản + Shop demo (trái) song song Giao diện (phải), cao bằng nhau. */}
        <div className="flex min-w-0 flex-col gap-6">
          <Section icon={CircleUserIcon} title="Tài khoản" description="Thông tin đăng nhập hiện tại">
            {loading ? (
              <Skeleton className="h-12 w-64" />
            ) : user ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-4 pb-4">
                  <div className="flex items-center gap-3">
                    <Avatar className="size-12">
                      <AvatarFallback className="bg-primary/10 text-base font-semibold text-primary">
                        {user.username.replace(/[^a-z0-9]/gi, "").slice(0, 2).toUpperCase()}
                      </AvatarFallback>
                    </Avatar>
                    <div>
                      <p className="font-semibold">{user.display_name || user.username}</p>
                      <p className="font-mono text-xs text-muted-foreground">{user.username}</p>
                    </div>
                  </div>
                  <Button variant="destructive" onClick={() => void logout()}>
                    <LogOutIcon aria-hidden /> Đăng xuất
                  </Button>
                </div>
                <Row label="Vai trò" hint={user.role === "lead" ? "Được duyệt / từ chối đề xuất khắc phục" : "Xem incident, gửi đề xuất để Team Lead duyệt"}>
                  <Badge variant={user.role === "lead" ? "default" : "secondary"}>{ROLE_LABEL[user.role]}</Badge>
                </Row>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">Chưa đăng nhập.</p>
            )}
          </Section>

          <UrlSection
            canEdit={user?.role === "lead"}
            fields={["shop"]}
            icon={StoreIcon}
            title="Shop demo"
            description="Trang Online Boutique để xem sự cố ảnh hưởng người dùng"
            className="flex-1"
          />
        </div>

        <Section icon={SunIcon} title="Giao diện" description="Lưu trên trình duyệt này" className="h-full">
          <Row label="Chế độ màu" hint="Sáng, tối hoặc theo hệ điều hành">
            <ModePicker />
          </Row>
          <Row label="Màu chủ đạo" hint="Nút, sidebar, liên kết và biểu đồ">
            <AccentPicker />
          </Row>
          <Row label="Hướng dẫn làm quen" hint="Xem lại tour giới thiệu toàn bộ ứng dụng và các trang chi tiết">
            <Button variant="outline" onClick={restartTours}>
              <CompassIcon aria-hidden />
              Xem lại hướng dẫn
            </Button>
          </Row>
          {!isMobile ? (
            <Row label="Thu gọn sidebar" hint="Chỉ hiện biểu tượng · phím tắt Ctrl/⌘ + B">
              <Switch checked={!open} onChange={(collapsed) => setOpen(!collapsed)} label="Thu gọn sidebar" />
            </Row>
          ) : null}
        </Section>

        {/* Hàng 2: Hệ thống (trái) và Công cụ giám sát (phải) ngang hàng, cao bằng nhau tuyệt đối. */}
        <Section icon={ServerIcon} title="Hệ thống" description="Thông tin bản đang chạy" className="h-full">
          <Row label="Phiên bản" hint="Backend và giao diện (cùng commit, deploy cùng lúc)">
            <Value v={version} render={(d) => <VersionLine d={d} />} />
          </Row>
          {mismatch ? (
            <Row
              label="Phiên bản giao diện"
              hint={
                <span className="flex items-center gap-1 text-warning">
                  <TriangleAlertIcon className="size-3.5" aria-hidden /> Khác commit với backend: một bên chưa deploy xong
                </span>
              }
            >
              <Value v={webVersion} render={(d) => <VersionLine d={d} />} />
            </Row>
          ) : null}
          <Row label="Trợ lý AI" hint="LangGraph, model LLM và model embedding đang dùng">
            <Value v={agent} render={(d) => (
              // Mỗi thông tin một dòng, căn phải (G5-36).
              <span className="flex flex-col items-end gap-1 text-right">
                {d.langgraph_version ? <StackItem label="LangGraph" value={`v${d.langgraph_version}`} /> : null}
                {d.llm_model ? <StackItem label="LLM" value={`${d.llm_provider ?? "openai"} ${d.llm_model}`} /> : null}
                {d.embedding_model ? (
                  <StackItem label="Embedding" value={`${d.embedding_provider ?? "openai"} ${d.embedding_model}`} />
                ) : null}
                {!d.llm_model ? <span>{d.agent}</span> : null}
                {d.llm_configured === false ? (
                  <Badge className="bg-warning/15 text-warning" title="Chưa có OPENAI_API_KEY: agent chạy stub, RAG tìm theo từ khoá">
                    Chưa có API key (mock)
                  </Badge>
                ) : (
                  <Badge className={d.status === "ready" ? "bg-success/15 text-success" : "bg-warning/15 text-warning"}>
                    {d.status === "ready" ? "Sẵn sàng" : d.status}
                  </Badge>
                )}
              </span>
            )} />
          </Row>
          <Row label="Hướng dẫn & hỗ trợ" hint="Tài liệu 10 chương: bắt đầu nhanh theo vai trò, phân quyền, xử lý lỗi, thuật ngữ">
            <Link href={DOCS_HREF} className={buttonVariants({ variant: "outline" })}>
              <BookOpenIcon aria-hidden /> Mở tài liệu
            </Link>
          </Row>
        </Section>

        <UrlSection
          canEdit={user?.role === "lead"}
          fields={MONITORING_TOOLS}
          icon={ActivityIcon}
          title="Công cụ giám sát"
          description="Prometheus, Grafana, Jaeger, Alertmanager mở từ bằng chứng"
          className="h-full"
        />
      </div>
    </main>
  );
}

type Draft = Partial<Record<LinkTarget, string>>;

const LABEL: Record<LinkTarget, string> = { ...MONITORING_TOOL_LABEL, shop: SHOP_LABEL };

const toDraft = (d: MonitoringSettings, fields: LinkTarget[]): Draft =>
  Object.fromEntries(fields.map((t) => [t, d[urlField(t)] ?? ""]));

/**
 * Một thẻ URL trên trang Cài đặt ("Công cụ giám sát" hoặc "Shop demo"), cùng khoá `monitoring` của backend. Trống = mặc
 * định http://<hostname đang mở dashboard>:<NodePort>. Team Lead sửa (backend vẫn chặn SRE và ghi audit); kiểm URL ở
 * form chỉ để báo sớm, backend là chốt chặn. PUT thay cả bộ, nên trường của thẻ khác giữ giá trị đang lưu.
 */
function UrlSection({
  canEdit,
  fields,
  icon,
  title,
  description,
  className,
}: {
  canEdit: boolean;
  fields: LinkTarget[];
  icon: LucideIcon;
  title: string;
  description: string;
  className?: string;
}) {
  const settings = useMonitoringSettings();
  const effective = useMonitoringUrls();
  const shopUrl = useShopUrl();
  const [draft, setDraft] = useState<Draft | null>(null); // null = không ở chế độ sửa
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const data = settings.state === "ok" ? settings.data : null;
  const errors = draft ? Object.fromEntries(fields.map((t) => [t, checkMonitoringUrl(draft[t] ?? "")])) : null;
  const invalid = errors ? Object.values(errors).some(Boolean) : false;
  const effectiveUrl = (t: LinkTarget) => (t === "shop" ? shopUrl : (effective?.urls[t] ?? null));

  const save = async (next: Draft) => {
    if (!data) return;
    setSaving(true);
    setError(null);
    const value = (t: LinkTarget) => (fields.includes(t) ? (next[t] ?? "").trim() || null : data[urlField(t)]);
    try {
      await saveMonitoringSettings({
        prometheus_url: value("prometheus"),
        grafana_url: value("grafana"),
        jaeger_url: value("jaeger"),
        alertmanager_url: value("alertmanager"),
        shop_url: value("shop"),
      });
      setDraft(null);
      setSaved(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Không lưu được, thử lại sau.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Section icon={icon} title={title} description={description} className={className}>
      {fields.map((tool) => {
        const port = data?.default_ports[tool] ?? (data ? DEFAULT_PORT[tool] : undefined);
        const custom = data?.[urlField(tool)] ?? null;
        const url = effectiveUrl(tool);
        return (
          <Row
            key={tool}
            label={LABEL[tool]}
            hint={settings.state === "error" ? "Không đọc được cấu hình, đang dùng mặc định" : custom ? "Đã cấu hình" : `Mặc định · NodePort ${port ?? "—"}`}
          >
            {draft ? (
              <div className="flex w-80 max-w-full flex-col gap-1">
                <Input
                  value={draft[tool] ?? ""}
                  onChange={(e) => setDraft({ ...draft, [tool]: e.target.value })}
                  placeholder={tool === "shop" ? SHOP_PUBLIC_EXAMPLE : url && !custom ? url : `http://<hostname>:${port ?? ""}`}
                  aria-label={`URL ${LABEL[tool]}`}
                  aria-invalid={Boolean(errors?.[tool])}
                  inputMode="url"
                  spellCheck={false}
                  className="font-mono"
                />
                {errors?.[tool] ? (
                  <p className="text-xs text-destructive">{errors[tool]}</p>
                ) : (
                  <p className="text-xs text-muted-foreground">Trống = mặc định (qua Tailscale); domain public thì nhập URL public</p>
                )}
              </div>
            ) : url ? (
              <a href={url} target="_blank" rel="noopener noreferrer" className="max-w-80 truncate font-mono text-link" title={url}>
                {url}
              </a>
            ) : (
              <Skeleton className="h-5 w-48" />
            )}
          </Row>
        );
      })}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-4">
        <p className="text-xs text-muted-foreground">
          {data?.updated_by ? `Sửa lần cuối bởi ${data.updated_by}${data.updated_at ? ` lúc ${formatDateTime(data.updated_at)}` : ""}` : "Chưa ai sửa: đang dùng mặc định"}
          {saved && !draft ? " · Đã lưu" : ""}
        </p>
        {canEdit ? (
          draft ? (
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" disabled={saving} onClick={() => setDraft(Object.fromEntries(fields.map((t) => [t, ""])))}>
                Đặt lại mặc định
              </Button>
              <Button variant="outline" disabled={saving} onClick={() => (setDraft(null), setError(null))}>
                Huỷ
              </Button>
              <Button disabled={saving || invalid} onClick={() => void save(draft)}>
                {saving ? "Đang lưu…" : "Lưu"}
              </Button>
            </div>
          ) : (
            <Button variant="outline" disabled={!data} onClick={() => data && (setDraft(toDraft(data, fields)), setSaved(false))}>
              Sửa
            </Button>
          )
        ) : (
          <p className="text-xs text-muted-foreground">Chỉ Team Lead sửa được</p>
        )}
      </div>
      {error ? (
        <p role="alert" className="pt-2 text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </Section>
  );
}
