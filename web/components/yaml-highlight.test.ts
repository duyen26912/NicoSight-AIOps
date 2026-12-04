// Tô màu YAML (G5-36): không mất / thêm ký tự nào, và tô đúng loại token.
import { isValidElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { PLAYBOOK } from "@/app/chaos/playbook";

import { highlightYaml } from "./yaml-highlight";

type Tok = { text: string; cls: string | null };

const tokens = (nodes: ReactNode[]): Tok[] =>
  nodes.map((n) =>
    isValidElement<{ className: string; children: string }>(n)
      ? { text: n.props.children, cls: n.props.className }
      : { text: String(n), cls: null },
  );
const text = (src: string) => tokens(highlightYaml(src)).map((t) => t.text).join("");
const clsOf = (src: string, piece: string) => tokens(highlightYaml(src)).find((t) => t.text === piece)?.cls;

describe("highlightYaml", () => {
  it("ghép lại đúng nguyên văn mọi manifest của sổ tay chaos", () => {
    for (const p of Object.values(PLAYBOOK)) if (p.manifest) expect(text(p.manifest)).toBe(p.manifest);
  });

  it("tô khoá, chuỗi, số, literal, comment, dấu list", () => {
    const src = 'spec:\n  duration: "5m"\n  workers: 2\n  enabled: true # bật\n  - { key: app, values: [a, b] }';
    expect(text(src)).toBe(src);
    expect(clsOf(src, "duration")).toContain("sky");
    expect(clsOf(src, '"5m"')).toContain("emerald");
    expect(clsOf(src, "2")).toContain("violet");
    expect(clsOf(src, "true")).toContain("orange");
    expect(clsOf(src, "# bật")).toContain("zinc-500");
    expect(clsOf(src, "key")).toContain("sky"); // khoá trong flow mapping
    expect(clsOf(src, "app")).toContain("zinc-100");
  });

  it("dấu # trong chuỗi không phải comment", () => {
    expect(clsOf('a: "x # y"', '"x # y"')).toContain("emerald");
  });
});
