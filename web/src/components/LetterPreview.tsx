import type { ReactNode } from "react";
import { parseMarkdown, type Inline } from "../logic/markdown";

function inline(nodes: Inline[]): ReactNode[] {
  return nodes.map((n, i) => {
    switch (n.t) {
      case "text": return n.v;
      case "strong": return <strong key={i}>{inline(n.c)}</strong>;
      case "em": return <em key={i}>{inline(n.c)}</em>;
      case "code": return <code key={i}>{n.v}</code>;
      case "link": return <a key={i} href={n.href} rel="noopener noreferrer" target="_blank">{inline(n.c)}</a>;
    }
  });
}

/** Builds React elements from parsed Markdown. No HTML string is ever handed to the page. */
export function LetterPreview({ markdown }: { markdown: string }) {
  const blocks = parseMarkdown(markdown);
  return (
    <div className="letter-preview">
      {blocks.map((b, i) => {
        switch (b.t) {
          case "h": { const H = (`h${b.level + 1}` as "h2" | "h3" | "h4"); return <H key={i}>{inline(b.c)}</H>; }
          case "p": return <p key={i}>{inline(b.c)}</p>;
          case "ul": return <ul key={i}>{b.items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ul>;
          case "ol": return <ol key={i}>{b.items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ol>;
          case "quote": return <blockquote key={i}>{inline(b.c)}</blockquote>;
          case "hr": return <hr key={i} />;
          case "table": return (
            <div key={i} className="table-wrap"><table>
              <thead><tr>{b.head.map((c, j) => <th key={j}>{inline(c)}</th>)}</tr></thead>
              <tbody>{b.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{inline(c)}</td>)}</tr>)}</tbody>
            </table></div>
          );
        }
      })}
    </div>
  );
}
