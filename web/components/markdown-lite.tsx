// Hiển thị markdown của runbook (knowledge/runbooks/*.md) mà không thêm thư viện: tiêu đề, danh sách "- ", bảng "|",
// đoạn văn; trong dòng: **đậm**, _nghiêng_, `code`, [chữ](link). Dựng thành phần React (không dangerouslySetInnerHTML),
// nên nội dung không thể chèn HTML / script. Link tới runbook khác (rb-06-pod-failure.md) gọi `onRunbookLink`.
import { Fragment, type ReactNode } from "react";

import { cn } from "@/lib/utils";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "table"; header: string[]; rows: string[][] }
  | { kind: "para"; text: string };

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());

const isTableSep = (line: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);

export function parseBlocks(md: string): Block[] {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      blocks.push({ kind: "heading", level: h[1].length, text: h[2] });
      i++;
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && lines[i].trim()) {
        if (/^\s*[-*]\s+/.test(lines[i])) items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
        else if (items.length) items[items.length - 1] += ` ${lines[i].trim()}`; // dòng nối tiếp của mục trước
        i++;
      }
      blocks.push({ kind: "list", items });
      continue;
    }
    if (line.trim().startsWith("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const header = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(cells(lines[i++]));
      blocks.push({ kind: "table", header, rows });
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\s*[-*]\s+|\s*\|)/.test(lines[i])) para.push(lines[i++].trim());
    if (!para.length) para.push(lines[i++].trim()); // dòng "|" lẻ không thành bảng
    blocks.push({ kind: "para", text: para.join(" ") });
  }
  return blocks;
}

/** ID runbook từ link markdown, vd. "rb-06-pod-failure.md" hoặc "../runbooks/rb-06-pod-failure.md#phan-biet". */
export function runbookIdFromHref(href: string): string | null {
  const m = /(rb-[\w-]+)\.md(#[\w-]+)?$/.exec(href);
  return m ? `${m[1]}${m[2] ?? ""}` : null;
}

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|(?<![\w])_[^_]+_(?![\w]))/g;

function Inline({ text, onRunbookLink }: { text: string; onRunbookLink?: (id: string) => void }) {
  const parts = text.split(INLINE).filter(Boolean);
  return (
    <>
      {parts.map((p, i) => {
        if (p.startsWith("**") && p.endsWith("**"))
          return (
            <strong key={i} className="font-semibold">
              <Inline text={p.slice(2, -2)} onRunbookLink={onRunbookLink} />
            </strong>
          );
        if (p.startsWith("`") && p.endsWith("`"))
          return (
            <code key={i} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
              {p.slice(1, -1)}
            </code>
          );
        if (p.startsWith("_") && p.endsWith("_") && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>;
        const link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(p);
        if (link) {
          const rb = runbookIdFromHref(link[2]);
          if (rb && onRunbookLink)
            return (
              <button key={i} type="button" className="text-primary underline-offset-2 hover:underline" onClick={() => onRunbookLink(rb)}>
                {link[1]}
              </button>
            );
          if (/^https?:\/\//.test(link[2]))
            return (
              <a key={i} href={link[2]} target="_blank" rel="noreferrer" className="text-primary underline-offset-2 hover:underline">
                {link[1]}
              </a>
            );
          return <Fragment key={i}>{link[1]}</Fragment>;
        }
        return <Fragment key={i}>{p}</Fragment>;
      })}
    </>
  );
}

export function MarkdownLite({
  source,
  className,
  onRunbookLink,
}: {
  source: string;
  className?: string;
  onRunbookLink?: (id: string) => void;
}): ReactNode {
  const blocks = parseBlocks(source);
  return (
    <div className={cn("space-y-3 text-sm leading-6 text-foreground", className)}>
      {blocks.map((b, i) => {
        if (b.kind === "heading")
          return (
            <p key={i} className="font-semibold">
              <Inline text={b.text} onRunbookLink={onRunbookLink} />
            </p>
          );
        if (b.kind === "list")
          return (
            <ul key={i} className="list-disc space-y-1 pl-5 marker:text-muted-foreground">
              {b.items.map((it, j) => (
                <li key={j}>
                  <Inline text={it} onRunbookLink={onRunbookLink} />
                </li>
              ))}
            </ul>
          );
        if (b.kind === "table")
          return (
            <div key={i} className="overflow-x-auto rounded-lg border">
              <table className="w-full text-left text-sm">
                <thead className="bg-muted/60">
                  <tr>
                    {b.header.map((c, j) => (
                      <th key={j} className="px-3 py-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        <Inline text={c} onRunbookLink={onRunbookLink} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {b.rows.map((r, j) => (
                    <tr key={j} className="border-t align-top">
                      {r.map((c, k) => (
                        <td key={k} className="px-3 py-2">
                          <Inline text={c} onRunbookLink={onRunbookLink} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        return (
          <p key={i}>
            <Inline text={b.text} onRunbookLink={onRunbookLink} />
          </p>
        );
      })}
    </div>
  );
}
