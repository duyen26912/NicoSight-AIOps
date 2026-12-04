// Tô màu YAML gọn (G5-36) cho khung terminal (`CommandBox language="yaml"`): manifest Chaos Mesh / K8s đơn giản (khoá,
// chuỗi, số, true/false/null, comment, dấu "-", flow `{ }` `[ ]`). Không phải parser đầy đủ (không anchor, block
// scalar nhiều dòng…), chỉ để đọc dễ hơn; chữ luôn là text node của React (không chèn HTML). Màu cho nền tối.
import type { ReactNode } from "react";

const C = {
  key: "text-sky-300",
  string: "text-emerald-300",
  number: "text-violet-300",
  literal: "text-orange-300",
  comment: "text-zinc-500 italic",
  punct: "text-zinc-500",
  text: "text-zinc-100",
};

// Trong phần giá trị: chuỗi trích dẫn · khoá trong flow mapping (`app:`) · số · true/false/null · dấu flow · chữ thường.
const VALUE_TOKEN = /("(?:[^"\\]|\\.)*"|'[^']*')|([\w.\-/]+)(?=:(?:\s|$))|(-?\d+(?:\.\d+)?)(?=[\s,\]}]|$)|\b(true|false|null|~)\b|([{}[\],:])|([^\s{}[\],:"']+)/g;

function valueTokens(text: string, keyPrefix: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(VALUE_TOKEN)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at)); // khoảng trắng giữa các token
    const cls = m[1] ? C.string : m[2] ? C.key : m[3] ? C.number : m[4] ? C.literal : m[5] ? C.punct : C.text;
    out.push(
      <span key={`${keyPrefix}-${i++}`} className={cls}>
        {m[0]}
      </span>,
    );
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Tách comment cuối dòng (`#` đầu dòng hoặc sau khoảng trắng, ngoài chuỗi trích dẫn). */
function splitComment(line: string): [string, string] {
  let quote: string | null = null;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quote) {
      if (ch === quote && line[i - 1] !== "\\") quote = null;
    } else if (ch === '"' || ch === "'") quote = ch;
    else if (ch === "#" && (i === 0 || /\s/.test(line[i - 1]))) return [line.slice(0, i), line.slice(i)];
  }
  return [line, ""];
}

function highlightLine(line: string, n: number): ReactNode[] {
  const [code, comment] = splitComment(line);
  const out: ReactNode[] = [];
  // Thụt lề + dấu "-" của list + khoá "key:" ở đầu dòng.
  const m = /^(\s*)(-\s+)?(?:([\w.\-/]+)(:)(?=\s|$))?/.exec(code)!;
  const [head, indent, dash, key, colon] = m;
  if (indent) out.push(indent);
  if (dash)
    out.push(
      <span key={`${n}-d`} className={C.punct}>
        {dash}
      </span>,
    );
  if (key) {
    out.push(
      <span key={`${n}-k`} className={C.key}>
        {key}
      </span>,
      <span key={`${n}-c`} className={C.punct}>
        {colon}
      </span>,
    );
  }
  out.push(...valueTokens(code.slice(head.length), `${n}-v`));
  if (comment)
    out.push(
      <span key={`${n}-#`} className={C.comment}>
        {comment}
      </span>,
    );
  return out;
}

/** Các dòng YAML đã tô màu (giữ nguyên xuống dòng). */
export function highlightYaml(src: string): ReactNode[] {
  return src.split("\n").flatMap((line, n) => (n === 0 ? highlightLine(line, n) : ["\n", ...highlightLine(line, n)]));
}
