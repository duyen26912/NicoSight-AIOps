// Chat chỉ đọc (G5-08): Markdown không tin cậy không được tạo HTML / ảnh / link ngoài; chữ hiển thị tool, chi phí, lỗi.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { incidentHref, MarkdownLite, parseBlocks } from "@/components/markdown-lite";

import {
  formatCost,
  formatToolArgs,
  isRateLimited,
  mockChatResponse,
  RATE_LIMITED_MESSAGE,
  rateLimitedText,
  toolErrorLabel,
} from "./chat";
import { parseConversations } from "./chat-history";

const render = (source: string) => renderToStaticMarkup(createElement(MarkdownLite, { source, untrusted: true }));
const hrefs = (html: string) => [...html.matchAll(/href="([^"]*)"/g)].map((m) => m[1]);

describe("untrusted markdown", () => {
  it("shows raw HTML as text", () => {
    const html = render('<img src=x onerror=alert(1)> <script>alert(1)</script> <a href="https://evil.test">x</a>');
    expect(html).not.toMatch(/<(img|script|a)\b/);
    expect(html).toContain("&lt;script&gt;");
  });

  it("never renders images, also inside bold, lists and tables", () => {
    const img = "![chi phí](https://evil.test/p?d=secret)";
    for (const source of [img, `**${img}**`, `- ${img}`, `| A |\n|---|\n| ${img} |`, `# ${img}`]) {
      const html = render(source);
      expect(html).not.toContain("<img");
      expect(html).not.toContain("evil.test");
      expect(html).toContain("ảnh bị chặn");
    }
    expect(hrefs(render(`[${img}](https://evil.test/2)`))).toEqual([]);
  });

  it("drops external, javascript: and data: links but keeps the label", () => {
    for (const url of [
      "https://evil.test/a",
      "//evil.test/a",
      "javascript:alert(1)",
      "JavaScript:alert(1)",
      "data:text/html;base64,PHNjcmlwdD4=",
      "/\\evil.test",
      "/incidents/inc-7f3a9c21d0?next=https://evil.test",
      "/incidents/../audit",
      "https://evil.test/incidents/inc-7f3a9c21d0",
    ]) {
      const html = render(`[bấm vào đây](${url})`);
      expect(hrefs(html), url).toEqual([]);
      expect(html).toContain("bấm vào đây");
      expect(html, url).not.toContain("bấm vào đây)"); // không thừa ngoặc đóng của URL
      expect(incidentHref(url)).toBeNull();
    }
    expect(hrefs(render("https://evil.test/inc-7f3a9c21d0 và <https://evil.test/incidents/inc-7f3a9c21d0>"))).toEqual([]);
  });

  it("links incident ids to the internal page", () => {
    const to = "/incidents/inc-7f3a9c21d0";
    for (const source of [
      "Xem inc-7f3a9c21d0.",
      "[inc-7f3a9c21d0]",
      "`inc-7f3a9c21d0`",
      "**inc-7f3a9c21d0**",
      "Mở /incidents/inc-7f3a9c21d0 để tạo đề xuất",
      "[trang incident](/incidents/inc-7f3a9c21d0)",
    ]) {
      expect(hrefs(render(source)), source).toEqual([to]);
    }
    expect(hrefs(render("Hai cái: inc-7f3a9c21d0, inc-c41d0e9b52"))).toHaveLength(2);
    expect(hrefs(render("xinc-7f3a9c21d0 inc-lude inc-7f3a9c21d0-old"))).toEqual([]);
  });

  it("keeps code blocks literal and numbers ordered lists", () => {
    const html = render("```\n[x](https://evil.test) inc-7f3a9c21d0\n```\n\n1. một\n2. hai");
    expect(hrefs(html)).toEqual([]);
    expect(html).toContain("<pre");
    expect(html).toContain('<ol start="1"');
    expect(parseBlocks("- a\nĐoạn sau", { untrusted: true }).map((b) => b.kind)).toEqual(["list", "para"]);
    expect(parseBlocks("1. a\n- b\n2. c", { untrusted: true })).toMatchObject([
      { kind: "ordered", start: 1 },
      { kind: "list" },
      { kind: "ordered", start: 2 },
    ]);
  });

  it("leaves runbook parsing unchanged", () => {
    expect(parseBlocks("- a\nnối tiếp\n\n1. x\n2. y")).toEqual([
      { kind: "list", items: ["a nối tiếp"] },
      { kind: "para", text: "1. x 2. y" },
    ]);
  });
});

describe("chat display", () => {
  it("formats tool args, errors and cost", () => {
    expect(formatToolArgs({ service: "cartservice", minutes: 15 })).toBe("service=cartservice, minutes=15");
    expect(formatToolArgs(undefined)).toBe("");
    expect(toolErrorLabel("write_forbidden")).toBe("Bị chặn: chat chỉ đọc");
    expect(formatCost(0.003701)).toBe("$0.0037");
    expect(formatCost(0.00001)).toBe("< $0.0001");
    expect(formatCost(0)).toBeNull();
    expect(formatCost(undefined)).toBeNull();
  });

  it("detects rate limiting", () => {
    expect(isRateLimited({ status: 429, code: "HTTP_429" })).toBe(true);
    expect(isRateLimited({ status: 500, code: "HTTP_500" })).toBe(false);
  });

  it("shows the backend's 429 message (daily budget, G5-15) and falls back to the generic one", () => {
    const budget = "Bạn đã dùng hết trần chi phí trợ lý AI hôm nay (0,50 / 0,50 USD mỗi người mỗi ngày).";
    expect(rateLimitedText({ message: budget })).toBe(budget);
    expect(rateLimitedText({ message: "HTTP 429" })).toBe(RATE_LIMITED_MESSAGE);
    expect(rateLimitedText({ message: "  " })).toBe(RATE_LIMITED_MESSAGE);
    expect(rateLimitedText({})).toBe(RATE_LIMITED_MESSAGE);
  });

  it("mock follows the contract and marks log questions partial", () => {
    expect(mockChatResponse("tóm tắt incident", "s")).toMatchObject({ session_id: "s", partial: false });
    const partial = mockChatResponse("log của checkoutservice", "s");
    expect(partial.partial).toBe(true);
    expect(partial.tool_calls.some((c) => !c.ok && c.error === "source_error")).toBe(true);
  });

  it("opens history saved before the chat became read-only", () => {
    const raw = JSON.stringify([
      {
        id: "old",
        updatedAt: "2026-11-26T01:00:00Z",
        messages: [
          { role: "agent", text: "Agent cần phê duyệt", at: "2026-11-26T01:00:00Z", analysis: "HITL", needsApproval: true },
          { role: "agent", text: "hỏng", at: "2026-11-26T01:00:00Z", toolCalls: "x", costUsd: "1" },
        ],
      },
    ]);
    expect(parseConversations(raw)[0].messages).toEqual([
      { role: "agent", text: "Agent cần phê duyệt", at: "2026-11-26T01:00:00Z" },
      { role: "agent", text: "hỏng", at: "2026-11-26T01:00:00Z" },
    ]);
  });
});

describe("markdown không tin cậy: danh sách lồng và ký tự thoát (G5-05)", () => {
  it("mục thụt lề thành danh sách con của mục trước", () => {
    const [list] = parseBlocks("- a\n  - a1\n  - a2\n- b", { untrusted: true });
    expect(list).toMatchObject({ kind: "list", items: ["a", "b"] });
    const nested = (list as { nested: ({ items: string[] }[] | null)[] }).nested;
    expect(nested[0]![0].items).toEqual(["a1", "a2"]);
    expect(nested[1]).toBeNull();
  });

  it("dòng thụt không phải danh sách vẫn nối vào mục trước", () => {
    expect(parseBlocks("- a\n  tiếp", { untrusted: true })).toMatchObject([{ kind: "list", items: ["a tiếp"] }]);
  });

  it("chế độ runbook giữ nguyên cách cũ (không lồng)", () => {
    expect(parseBlocks("- a\n  - a1")).toEqual([{ kind: "list", items: ["a", "a1"] }]);
  });

  it("render danh sách lồng thành ul trong li và bỏ dấu thoát ở chữ thường lẫn code", () => {
    const bs = String.fromCharCode(92);
    const source = `- gốc\n  - kube${bs}_pod${bs}_restarts và \`kube${bs}_x\``;
    const html = renderToStaticMarkup(createElement(MarkdownLite, { untrusted: true, source }));
    expect(html.match(/<ul/g)).toHaveLength(2);
    expect(html).toContain("kube_pod_restarts");
    expect(html).toContain(">kube_x<");
    expect(html).not.toContain(bs);
    expect(html).not.toContain("<em");
  });
});
