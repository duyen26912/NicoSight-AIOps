"use client";

// Drawer chi tiết một kịch bản chaos (G5-36): bấm một dòng ở /chaos để xem kịch bản, cơ chế, kết quả mong đợi (nhãn đúng,
// triệu chứng, alert, đề xuất dự kiến), những gì thấy trên shop demo (giám khảo tự mở shop xem), lưu ý khi demo, lệnh theo dõi và manifest Chaos Mesh. Chỉ đọc; nút "Tạo sự cố"
// trong header dùng lại xác nhận và các giới hạn của trang.
import {
  BellRingIcon,
  ExternalLinkIcon,
  FileCodeIcon,
  InfoIcon,
  LightbulbIcon,
  StoreIcon,
  TargetIcon,
  TerminalIcon,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { CommandBox } from "@/components/command-box";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { shopPageUrl, useShopUrl } from "@/lib/monitoring-settings";
import type { ChaosScenario } from "@/lib/types";

import { MANIFEST_DIR, PLAYBOOK, playbookCommands, SHOP_DEMO, type ShopDemo } from "./playbook";

function Section({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: ReactNode }) {
  return (
    <section className="space-y-3 border-t px-5 py-5 first:border-t-0">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
        <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        {title}
      </h3>
      {children}
    </section>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-sm font-semibold text-foreground">{children}</dd>
    </div>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="list-disc space-y-1.5 pl-5 text-sm text-foreground marker:text-muted-foreground">
      {items.map((t) => (
        <li key={t}>{t}</li>
      ))}
    </ul>
  );
}

export function ScenarioDrawer({
  scenario,
  faultLabel,
  status,
  action,
  onClose,
}: {
  scenario: ChaosScenario | null;
  faultLabel: (fault: string) => string;
  /** Badge trạng thái (Đang chạy / Tạm khoá / Sẵn sàng), trang tính. */
  status?: ReactNode;
  /** Nút "Tạo sự cố" của trang (cùng xác nhận, cùng điều kiện khoá). */
  action?: ReactNode;
  onClose: () => void;
}) {
  return (
    <Sheet open={scenario !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="flex w-full flex-col gap-0 p-0 data-[side=right]:w-full data-[side=right]:sm:w-[85vw] data-[side=right]:sm:max-w-none data-[side=right]:lg:w-[48vw]">
        {scenario ? <Body s={scenario} faultLabel={faultLabel} status={status} action={action} /> : null}
      </SheetContent>
    </Sheet>
  );
}

function Body({
  s,
  faultLabel,
  status,
  action,
}: {
  s: ChaosScenario;
  faultLabel: (fault: string) => string;
  status?: ReactNode;
  action?: ReactNode;
}) {
  const p = PLAYBOOK[s.id];
  return (
    <>
      <SheetHeader className="shrink-0 gap-2 border-b px-5 py-4 pr-12">
        <SheetTitle className="text-base font-semibold">{s.title}</SheetTitle>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm text-muted-foreground">{s.id}</span>
          <Badge variant="outline">{faultLabel(s.fault_type)}</Badge>
          {s.kind === "deploy" ? <Badge variant="outline">Deploy thật</Badge> : null}
          {status}
        </div>
        <SheetDescription>{s.description}</SheetDescription>
        {action ? <div className="pt-1">{action}</div> : null}
      </SheetHeader>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {!p ? (
          <Section icon={InfoIcon} title="Kịch bản">
            <p className="text-sm text-muted-foreground">Chưa có sổ tay cho kịch bản này.</p>
          </Section>
        ) : (
          <>
            <Section icon={InfoIcon} title="Kịch bản">
              <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
                <Field label="Service đích">
                  <span className="font-mono">{s.target}</span>
                </Field>
                <Field label="Loại lỗi">{faultLabel(s.fault_type)}</Field>
                <Field label="Đối tượng tạo ra">{p.resource}</Field>
                <Field label="Thời gian lỗi">{p.duration}</Field>
                <Field label="Tự xoá">10 phút sau khi tạo</Field>
                <Field label="Giới hạn">1 sự cố mỗi lúc, 1 lần / 5 phút mỗi tài khoản</Field>
              </dl>
              <div>
                <p className="text-xs text-muted-foreground">Cơ chế</p>
                <p className="mt-1 text-sm leading-relaxed text-foreground">{p.mechanism}</p>
              </div>
            </Section>

            {SHOP_DEMO[s.id] ? <ShopSection demo={SHOP_DEMO[s.id]} /> : null}

            <Section icon={TargetIcon} title="Kết quả mong đợi">
              <dl className="space-y-4">
                <Field label="Nhãn đúng (dùng để chấm RCA)">
                  <span className="font-mono">
                    {s.target} · {s.fault_type}
                  </span>
                </Field>
                <div>
                  <dt className="mb-1.5 text-xs text-muted-foreground">Triệu chứng</dt>
                  <dd>
                    <Bullets items={p.symptoms} />
                  </dd>
                </div>
                <div>
                  <dt className="mb-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
                    <BellRingIcon className="size-3.5" aria-hidden />
                    Alert dự kiến (tuỳ tải lúc tiêm)
                  </dt>
                  <dd className="flex flex-wrap gap-1.5">
                    {p.alerts.map((a) => (
                      <Badge key={a} variant="outline" className="font-mono">
                        {a}
                      </Badge>
                    ))}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">Đề xuất khắc phục dự kiến</dt>
                  <dd className="mt-1 text-sm leading-relaxed text-foreground">{p.remediation}</dd>
                </div>
              </dl>
            </Section>

            <Section icon={LightbulbIcon} title="Lưu ý khi test / demo">
              <Bullets items={p.notes} />
            </Section>

            <Section icon={TerminalIcon} title="Lệnh">
              <p className="text-sm text-muted-foreground">
                Chạy trên server (thư mục <span className="font-mono">~/doan/infra</span>, Makefile đã đặt KUBECONFIG).
              </p>
              <div className="space-y-3">
                {playbookCommands(s.id, p).map((c) => (
                  <div key={c.command} className="space-y-1.5">
                    <p className="text-xs text-muted-foreground">{c.label}</p>
                    <CommandBox command={c.command} />
                  </div>
                ))}
              </div>
            </Section>

            <Section icon={FileCodeIcon} title={p.manifest ? "Manifest Chaos Mesh" : "Thay đổi trên Deployment"}>
              {p.manifest ? (
                <>
                  <p className="font-mono text-xs text-muted-foreground">
                    {MANIFEST_DIR}/{s.id}.yaml
                  </p>
                  <CommandBox command={p.manifest} shell={false} language="yaml" fullHeight />
                </>
              ) : (
                <>
                  <p className="text-sm text-muted-foreground">
                    Dashboard thêm biến môi trường vào container <span className="font-mono">server</span> của Deployment{" "}
                    <span className="font-mono">{s.target}</span> (đặc tả ở <span className="font-mono">src/services/chaos.py</span>,{" "}
                    <span className="font-mono">DEPLOY_FAULTS</span>); hết 10 phút hoặc reset thì gỡ biến này.
                  </p>
                  <CommandBox command="EXTRA_LATENCY=400ms" shell={false} />
                </>
              )}
            </Section>
          </>
        )}
      </div>
    </>
  );
}

/** "Trên shop demo": mở trang nào của Online Boutique, thấy gì, khi nào hết. URL shop lấy từ trang Cài đặt. */
function ShopSection({ demo }: { demo: ShopDemo }) {
  const shop = useShopUrl();
  return (
    <Section icon={StoreIcon} title="Trên shop demo">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Mở shop ở tab mới sau khi tạo sự cố để thấy người dùng bị ảnh hưởng ra sao. Loadgenerator luôn tạo traffic, nên alert
          vẫn bắn dù không ai bấm.
        </p>
        {shop ? (
          <a href={shopPageUrl(shop, "/")} target="_blank" rel="noopener noreferrer" className={buttonVariants({ variant: "outline", size: "sm" })}>
            <StoreIcon aria-hidden /> Mở shop demo
          </a>
        ) : null}
      </div>
      <div>
        <p className="mb-1.5 text-xs text-muted-foreground">Làm theo</p>
        <ol className="space-y-1.5">
          {demo.steps.map((step, i) => (
            <li key={`${step.path}-${step.label}`} className="flex items-start justify-between gap-3 text-sm">
              <span className="flex gap-2">
                <span className="w-4 shrink-0 text-right text-muted-foreground">{i + 1}.</span>
                <span>
                  {step.label} <span className="font-mono text-xs text-muted-foreground">{step.path}</span>
                </span>
              </span>
              {shop ? (
                <a
                  href={shopPageUrl(shop, step.path)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex shrink-0 items-center gap-1 text-link hover:underline"
                >
                  Mở <ExternalLinkIcon className="size-3.5" aria-hidden />
                </a>
              ) : null}
            </li>
          ))}
        </ol>
      </div>
      <div>
        <p className="mb-1.5 text-xs text-muted-foreground">Sẽ thấy</p>
        <Bullets items={demo.expect} />
      </div>
      <div>
        <p className="text-xs text-muted-foreground">Khi nào bình thường lại</p>
        <p className="mt-1 text-sm leading-relaxed text-foreground">{demo.recovery}</p>
      </div>
    </Section>
  );
}
