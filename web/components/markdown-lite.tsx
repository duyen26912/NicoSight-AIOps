// Hiển thị markdown của runbook (knowledge/runbooks/*.md) mà không thêm thư viện: tiêu đề, danh sách "- ", bảng "|",
// đoạn văn; trong dòng: **đậm**, _nghiêng_, `code`, [chữ](link). Dựng thành phần React (không dangerouslySetInnerHTML),
// nên nội dung không thể chèn HTML / script. Link tới runbook khác (rb-06-pod-failure.md) gọi `onRunbookLink`.
//
// `untrusted` (câu trả lời chat, G5-08): nội dung có thể chứa chữ lấy từ log / alert do kẻ tấn công kiểm soát, nên
// không render ảnh (URL ảnh làm rò dữ liệu) và không tạo link ra ngoài (kể cả javascript: / data:); link duy nhất là
// trang incident nội bộ (`inc-…` → /incidents/{id}). Chế độ này hiểu thêm khối ```, danh sách đánh số, danh sách lồng
// nhau (thụt lề) và ký tự thoát `\_` (post-mortem G5-05).
import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import { cn } from "@/lib/utils";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; items: string[]; nested?: (Block[] | null)[] }
  | { kind: "ordered"; start: number; items: string[]; nested?: (Block[] | null)[] }
  | { kind: "code"; text: string }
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

const FENCE = /^\s*```/;
const BULLET = /^\s*[-*]\s+/;
const NUMBERED = /^\s*(\d{1,3})[.)]\s+/;

const indentOf = (l: string) => /^\s*/.exec(l)![0].length;

export function parseBlocks(md: string, { untrusted = false }: { untrusted?: boolean } = {}): Block[] {
  const startsBlock = (l: string) => /^(#{1,6}\s|\s*[-*]\s+|\s*\|)/.test(l) || (untrusted && (FENCE.test(l) || NUMBERED.test(l)));
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    if (untrusted && FENCE.test(line)) {
      const code: string[] = [];
      i++;
      while (i < lines.length && !FENCE.test(lines[i])) code.push(lines[i++]);
      i++; // dòng đóng (khối chưa đóng thì lấy đến hết)
      blocks.push({ kind: "code", text: code.join("\n") });
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      blocks.push({ kind: "heading", level: h[1].length, text: h[2] });
      i++;
      continue;
    }
    const numbered = untrusted ? NUMBERED.exec(line) : null;
    if (BULLET.test(line) || numbered) {
      const marker = numbered ? NUMBERED : BULLET;
      const items: string[] = [];
      if (untrusted) {
        // Mục con: dòng thụt sâu hơn mục đầu thuộc về mục trước; dòng bắt đầu bằng "-" / "1." trong đó là danh sách lồng.
        const base = indentOf(line);
        const subs: string[][] = [];
        while (i < lines.length && lines[i].trim()) {
          const l = lines[i];
          if (indentOf(l) <= base && marker.test(l)) {
            items.push(l.replace(marker, ""));
            subs.push([]);
          } else if (items.length && indentOf(l) > base) subs[subs.length - 1].push(l);
          else break;
          i++;
        }
        const nested = subs.map((sub, k) => {
          const at = sub.findIndex((l) => BULLET.test(l) || NUMBERED.test(l));
          const text = (at < 0 ? sub : sub.slice(0, at)).map((l) => l.trim());
          if (text.length) items[k] += ` ${text.join(" ")}`;
          if (at < 0) return null;
          const rest = sub.slice(at);
          const cut = Math.min(...rest.map(indentOf));
          return parseBlocks(rest.map((l) => l.slice(cut)).join("\n"), { untrusted });
        });
        const extra = nested.some(Boolean) ? { nested } : {};
        blocks.push(numbered ? { kind: "ordered", start: Number(numbered[1]), items, ...extra } : { kind: "list", items, ...extra });
        continue;
      }
      while (i < lines.length && lines[i].trim()) {
        if (marker.test(lines[i])) items.push(lines[i].replace(marker, ""));
        else if (items.length) items[items.length - 1] += ` ${lines[i].trim()}`; // dòng nối tiếp của mục trước
        i++;
      }
      blocks.push(numbered ? { kind: "ordered", start: Number(numbered[1]), items } : { kind: "list", items });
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
    while (i < lines.length && lines[i].trim() && !startsBlock(lines[i])) para.push(lines[i++].trim());
    if (!para.length) para.push(lines[i++].trim()); // dòng "|" lẻ không thành bảng
    blocks.push({ kind: "para", text: para.join(untrusted ? "\n" : " ") });
  }
  return blocks;
}

/** ID runbook từ link markdown, vd. "rb-06-pod-failure.md" hoặc "../runbooks/rb-06-pod-failure.md#phan-biet". */
export function runbookIdFromHref(href: string): string | null {
  const m = /(rb-[\w-]+)\.md(#[\w-]+)?$/.exec(href);
  return m ? `${m[1]}${m[2] ?? ""}` : null;
}

const INCIDENT_ID = "inc-[0-9a-f]{6,32}";
const INCIDENT_REF = new RegExp(`^(?:/incidents/)?(${INCIDENT_ID})$`);
/** `inc-…` hoặc `/incidents/inc-…` đứng riêng trong chữ; không bắt phần nằm trong URL ngoài hay từ dài hơn. */
const INCIDENT_IN_TEXT = new RegExp(`(?<![\\w./-])((?:/incidents/)?${INCIDENT_ID})(?![\\w-])`, "g");

/** Đường dẫn nội bộ cho link trong nội dung không tin cậy; mọi thứ khác (http, //, javascript:, data:…) là null. */
export function incidentHref(ref: string): string | null {
  const m = INCIDENT_REF.exec(ref.trim());
  return m ? `/incidents/${m[1]}` : null;
}

const LINK_CLASS = "text-link";

function IncidentLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} prefetch={false} className={cn(LINK_CLASS, "underline")}>
      {children}
    </Link>
  );
}

/** Chữ thường của nội dung không tin cậy: chỉ mã incident thành link. */
function IncidentText({ text }: { text: string }) {
  // split với nhóm bắt: phần tử ở vị trí lẻ là mã incident.
  return text.split(INCIDENT_IN_TEXT).map((part, i) => {
    const href = i % 2 ? incidentHref(part) : null;
    return href ? (
      <IncidentLink key={i} href={href}>
        {part}
      </IncidentLink>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    );
  });
}

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|(?<![\w])_[^_]+_(?![\w]))/g;
/** Như INLINE, thêm cú pháp ảnh (bắt cả ảnh để bỏ URL) và URL có một lớp ngoặc, vd. `javascript:alert(1)`. */
const INLINE_UNTRUSTED =
  /(!\[[^\]]*\]\((?:[^()]|\([^()]*\))*\)|\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:[^()]|\([^()]*\))+\)|(?<![\w])_[^_]+_(?![\w]))/g;

// Ký tự thoát markdown `\_`: đổi tạm sang ký tự vùng riêng trước khi tách cú pháp, trả lại ở chữ cuối cùng.
const ESCAPABLE = "\\`*_{}[]()#+-.!|~<>";
const ESCAPE_RE = /\\([\\`*_{}[\]()#+\-.!|~<>])/g;
const PRIVATE_START = 0xe000;
const protectEscapes = (s: string) => s.replace(ESCAPE_RE, (_, c: string) => String.fromCharCode(PRIVATE_START + ESCAPABLE.indexOf(c)));
const restoreEscapes = (s: string) =>
  s.replace(/[\ue000-\ue01f]/g, (c) => ESCAPABLE[c.charCodeAt(0) - PRIVATE_START] ?? c);

interface InlineProps {
  text: string;
  onRunbookLink?: (id: string) => void;
  untrusted?: boolean;
}

function Inline({ text, onRunbookLink, untrusted }: InlineProps) {
  const parts = (untrusted ? protectEscapes(text) : text).split(untrusted ? INLINE_UNTRUSTED : INLINE).filter(Boolean);
  const plain = (value: string) => (untrusted ? <IncidentText text={restoreEscapes(value)} /> : value);
  return (
    <>
      {parts.map((p, i) => {
        const image = untrusted ? /^!\[([^\]]*)\]\(.*\)$/.exec(p) : null;
        if (image)
          return (
            <span key={i} className="text-muted-foreground">
              [ảnh bị chặn{image[1] ? `: ${image[1]}` : ""}]
            </span>
          );
        if (p.startsWith("**") && p.endsWith("**"))
          return (
            <strong key={i} className="font-semibold">
              <Inline text={p.slice(2, -2)} onRunbookLink={onRunbookLink} untrusted={untrusted} />
            </strong>
          );
        if (p.startsWith("`") && p.endsWith("`")) {
          const code = (
            <code className={cn("rounded px-1 py-0.5 font-mono text-[0.85em]", untrusted ? "bg-card" : "bg-muted")}>
              {untrusted ? restoreEscapes(p.slice(1, -1)) : p.slice(1, -1)}
            </code>
          );
          const href = untrusted ? incidentHref(restoreEscapes(p.slice(1, -1))) : null;
          return href ? (
            <IncidentLink key={i} href={href}>
              {code}
            </IncidentLink>
          ) : (
            <Fragment key={i}>{code}</Fragment>
          );
        }
        if (p.startsWith("_") && p.endsWith("_") && p.length > 2) return <em key={i}>{plain(p.slice(1, -1))}</em>;
        const link = /^\[([^\]]+)\]\((.+)\)$/.exec(p);
        if (link) {
          if (untrusted) {
            const href = incidentHref(restoreEscapes(link[2]));
            return href ? (
              <IncidentLink key={i} href={href}>
                {restoreEscapes(link[1])}
              </IncidentLink>
            ) : (
              <IncidentText key={i} text={restoreEscapes(link[1])} />
            );
          }
          const rb = runbookIdFromHref(link[2]);
          if (rb && onRunbookLink)
            return (
              <button key={i} type="button" className={LINK_CLASS} onClick={() => onRunbookLink(rb)}>
                {link[1]}
              </button>
            );
          if (/^https?:\/\//.test(link[2]))
            return (
              <a key={i} href={link[2]} target="_blank" rel="noreferrer" className={LINK_CLASS}>
                {link[1]}
              </a>
            );
          return <Fragment key={i}>{link[1]}</Fragment>;
        }
        return <Fragment key={i}>{plain(p)}</Fragment>;
      })}
    </>
  );
}

export function MarkdownLite({
  source,
  className,
  onRunbookLink,
  untrusted = false,
}: {
  source: string;
  className?: string;
  onRunbookLink?: (id: string) => void;
  /** Nội dung do model sinh / lấy từ log, alert: không ảnh, không link ngoài. */
  untrusted?: boolean;
}): ReactNode {
  const inline = (text: string) => <Inline text={text} onRunbookLink={onRunbookLink} untrusted={untrusted} />;
  const items = (list: string[], nested?: (Block[] | null)[]) =>
    list.map((it, j) => (
      <li key={j}>
        {inline(it)}
        {nested?.[j] ? <div className="mt-1">{render(nested[j]!, 1)}</div> : null}
      </li>
    ));
  const render = (blocks: Block[], depth = 0): ReactNode =>
    blocks.map((b, i) => {
        if (b.kind === "heading") {
          // Câu trả lời chat / post-mortem (G7-02): tiêu đề là thẻ heading thật, lớn hơn chữ thường và cách khối trên một
          // chút để chia nhóm ý rõ ràng. Runbook, changelog giữ kiểu cũ.
          if (!untrusted)
            return (
              <p key={i} className="font-semibold">
                {inline(b.text)}
              </p>
            );
          const Tag = b.level <= 2 ? "h3" : "h4";
          return (
            <Tag key={i} className={cn("mb-1.5 font-semibold text-foreground [&:not(:first-child)]:pt-1", b.level <= 2 ? "text-base" : "text-sm")}>
              {inline(b.text)}
            </Tag>
          );
        }
        if (b.kind === "list")
          return (
            <ul key={i} className={cn("space-y-1 pl-5 marker:text-muted-foreground", depth ? "list-[circle]" : "list-disc")}>
              {items(b.items, b.nested)}
            </ul>
          );
        if (b.kind === "ordered")
          return (
            <ol key={i} start={b.start} className="list-decimal space-y-1 pl-5 marker:text-muted-foreground">
              {items(b.items, b.nested)}
            </ol>
          );
        if (b.kind === "code")
          return (
            <pre key={i} className="overflow-x-auto rounded-lg border bg-card p-2.5 font-mono text-xs">
              <code>{b.text}</code>
            </pre>
          );
        if (b.kind === "table")
          return (
            <div key={i} className={cn("overflow-x-auto rounded-lg border", untrusted && "bg-card")}>
              <table className="w-full text-left text-sm">
                <thead className="bg-muted/60">
                  <tr>
                    {b.header.map((c, j) => (
                      <th key={j} className="px-3 py-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        {inline(c)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {b.rows.map((r, j) => (
                    <tr key={j} className="border-t align-top">
                      {r.map((c, k) => (
                        <td key={k} className="px-3 py-2">
                          {inline(c)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        return (
          <p key={i} className={cn(untrusted && "whitespace-pre-line")}>
            {inline(b.text)}
          </p>
        );
    });
  return (
    <div className={cn("space-y-3 text-sm leading-6 text-foreground", className)}>{render(parseBlocks(source, { untrusted }))}</div>
  );
}
