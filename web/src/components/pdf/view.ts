import type { Highlight } from "../../api";

export const ZOOMS = [0.6, 0.8, 1, 1.25, 1.5, 2, 3];
const PHONE = 640;
type Box = Highlight["boxes"][number];

const leftmost = (boxes: Box[]) => boxes.reduce((a, b) => (b[0] < a[0] ? b : a));
const rightmost = (boxes: Box[]) => boxes.reduce((a, b) => (b[2] > a[2] ? b : a));
const reach = (boxes: Box[]) => (boxes.length ? rightmost(boxes)[2] - leftmost(boxes)[0] : 0);

/** The zoom a page opens at. A little wider than the pane, so the text is readable and the blank margins fall outside.
 *  A label and its number can sit far apart in a table: then smaller, but never too small to read. */
export function startZoom(windowWidth: number, pane: number, quote: Box[]): number {
  const [least, most] = windowWidth <= PHONE ? [1.5, 2] : [1, 1.25];
  return ZOOMS.filter((z) => z <= most && (z <= least || reach(quote) * pane * z <= pane - 24)).at(-1) ?? 1;
}

/** How far to scroll sideways so the quote is in view. When a label and its number do not both fit, the number wins. */
export function quoteLeft(quote: Box[], page: number, pane: number): number {
  if (!quote.length) return 0;
  const label = leftmost(quote), value = rightmost(quote);
  const spare = pane - reach(quote) * page;
  const start = label[0] * page - Math.max(8, Math.min(56, spare - 10)); // room for the clause number when there is any
  if (spare >= 18 || value[0] <= label[2]) return Math.max(0, start);
  return Math.max(0, Math.min(value[0] * page - 8, value[2] * page - pane + 10));
}
