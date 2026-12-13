// Sổ tay kịch bản (G5-36): đủ mọi kịch bản của mock / API, manifest chép trùng file trong infra (bỏ comment).
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { mocks } from "@/lib/mocks";

import { PLAYBOOK, playbookCommands, SHOP_DEMO } from "./playbook";

const INFRA = join(__dirname, "..", "..", "..", "infra", "manifests", "chaos-examples");

const stripComments = (yaml: string) =>
  yaml
    .split("\n")
    .filter((l) => !l.trimStart().startsWith("#"))
    .join("\n")
    .trim();

describe("PLAYBOOK", () => {
  it("có mục cho mọi kịch bản trong danh mục", () => {
    for (const s of mocks.chaosScenarios) expect(PLAYBOOK[s.id], s.id).toBeDefined();
  });

  it("manifest khớp file trong infra/manifests/chaos-examples", () => {
    for (const s of mocks.chaosScenarios) {
      const p = PLAYBOOK[s.id];
      if (s.kind === "deploy") {
        expect(p.manifest, s.id).toBeNull();
        continue;
      }
      const file = readFileSync(join(INFRA, `${s.id}.yaml`), "utf8");
      expect(p.manifest, s.id).toBe(stripComments(file));
    }
  });

  it("make target khớp danh sách CHAOS trong infra/Makefile", () => {
    const makefile = readFileSync(join(INFRA, "..", "..", "Makefile"), "utf8");
    const list = makefile.match(/^CHAOS := ([\s\S]*?)\ndefine/m)![1];
    const pairs = Object.fromEntries([...list.matchAll(/(\w+):([\w-]+)/g)].map((m) => [m[2], m[1]]));
    for (const s of mocks.chaosScenarios) expect(PLAYBOOK[s.id].make, s.id).toBe(pairs[s.id]);
  });

  it("lệnh: chaos mesh có make + xoá, deploy thì không", () => {
    const mesh = playbookCommands("currency-cpu-stress", PLAYBOOK["currency-cpu-stress"]).map((c) => c.command);
    expect(mesh).toContain("make chaos-cpu");
    expect(mesh).toContain("make chaos-clear");
    expect(mesh).toContain("kubectl -n boutique get stresschaos -l aiops.itops03/scenario=currency-cpu-stress");
    const deploy = playbookCommands("productcatalog-bad-deploy", PLAYBOOK["productcatalog-bad-deploy"]).map((c) => c.command);
    expect(deploy.some((c) => c.startsWith("make "))).toBe(false);
  });
});

describe("SHOP_DEMO", () => {
  it("mọi kịch bản có hướng dẫn trên shop, đường dẫn là trang có thật của Online Boutique", () => {
    for (const s of mocks.chaosScenarios) {
      const d = SHOP_DEMO[s.id];
      expect(d, s.id).toBeDefined();
      expect(d.steps.length, s.id).toBeGreaterThan(0);
      expect(d.expect.length, s.id).toBeGreaterThan(0);
      for (const step of d.steps) expect(step.path, s.id).toMatch(/^\/(cart|product\/[A-Z0-9]{10})?$/);
    }
  });
});
