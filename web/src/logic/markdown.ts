// A small Markdown reader for the letter preview. It makes plain data, never HTML,
// so the screen can build elements from it and nothing from the letter is ever trusted as markup.
import { safeHref } from "./safe";

export type Inline =
  | { t: "text"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "code"; v: string }
  | { t: "link"; href: string; c: Inline[] };

export type Block =
  | { t: "h"; level: 1 | 2 | 3; c: Inline[] }
  | { t: "p"; c: Inline[] }
  | { t: "ul"; items: Inline[][] }
  | { t: "ol"; items: Inline[][] }
  | { t: "quote"; c: Inline[] }
  | { t: "hr" }
  | { t: "table"; head: Inline[][]; rows: Inline[][][] };

const INLINE = /\\([*_#`[\]])|\*\*(.+?)\*\*|(?<![*\w])\*(?!\s)(.+?)\*(?![*\w])|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)/g;

export function parseInline(src: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const m of src.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ t: "text", v: src.slice(last, at) });
    if (m[1] !== undefined) out.push({ t: "text", v: m[1] }); // a sign the letter set aside as plain text
    else if (m[2] !== undefined) out.push({ t: "strong", c: parseInline(m[2]) });
    else if (m[3] !== undefined) out.push({ t: "em", c: parseInline(m[3]) });
    else if (m[4] !== undefined) out.push({ t: "code", v: m[4] });
    else if (m[5] !== undefined && m[6] !== undefined) {
      const href = safeHref(m[6]);
      // An unsafe link keeps its words and loses the link.
      out.push(href ? { t: "link", href, c: parseInline(m[5]) } : { t: "text", v: m[5] });
    }
    last = at + m[0].length;
  }
  if (last < src.length) out.push({ t: "text", v: src.slice(last) });
  return out;
}

const cells = (line: string): string[] => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export function parseMarkdown(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (!line.trim()) { i++; continue; }
    const h = /^(#{1,3})\s+(.*)$/.exec(line);
    if (h) { blocks.push({ t: "h", level: (h[1] ?? "#").length as 1 | 2 | 3, c: parseInline(h[2] ?? "") }); i++; continue; }
    if (/^(-{3,}|\*{3,})\s*$/.test(line)) { blocks.push({ t: "hr" }); i++; continue; }
    if (/^\s*[-*]\s+/.test(line)) {
      const items: Inline[][] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i] ?? "")) { items.push(parseInline((lines[i] ?? "").replace(/^\s*[-*]\s+/, ""))); i++; }
      blocks.push({ t: "ul", items });
      continue;
    }
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: Inline[][] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i] ?? "")) { items.push(parseInline((lines[i] ?? "").replace(/^\s*\d+[.)]\s+/, ""))); i++; }
      blocks.push({ t: "ol", items });
      continue;
    }
    if (/^>\s?/.test(line)) {
      const parts: string[] = [];
      while (i < lines.length && /^>\s?/.test(lines[i] ?? "")) { parts.push((lines[i] ?? "").replace(/^>\s?/, "")); i++; }
      blocks.push({ t: "quote", c: parseInline(parts.join(" ")) });
      continue;
    }
    if (line.includes("|") && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] ?? "")) {
      const head = cells(line).map(parseInline);
      i += 2;
      const rows: Inline[][][] = [];
      while (i < lines.length && (lines[i] ?? "").includes("|")) { rows.push(cells(lines[i] ?? "").map(parseInline)); i++; }
      blocks.push({ t: "table", head, rows });
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && (lines[i] ?? "").trim() && !/^(#{1,3}\s|\s*[-*]\s|\s*\d+[.)]\s|>)/.test(lines[i] ?? "")) { para.push(lines[i] ?? ""); i++; }
    // Two spaces at the end of a line keep the break. The styles show it.
    const text = para.map((l, n) => l.trim() + (n === para.length - 1 ? "" : l.endsWith("  ") ? "\n" : " ")).join("");
    blocks.push({ t: "p", c: parseInline(text) });
  }
  return blocks;
}
