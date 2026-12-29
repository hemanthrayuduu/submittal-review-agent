import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import type { Citation, Doc, Highlight, Hit } from "../../api";
import { fileUrl, searchDoc } from "../../client";
import { Loading } from "../States";
import { loadPdf } from "./loadPdf";
import { PdfPage } from "./PdfPage";

const ZOOMS = [0.6, 0.8, 1, 1.25, 1.5, 2, 3];
/** A little wider than the pane, so the text is readable and the blank margins fall outside. More on a phone. */
const startZoom = () => ZOOMS.indexOf(window.innerWidth <= 760 ? 2 : 1.25);

/** One document: a page at a time, with page controls, zoom, search and the quoted words highlighted. */
export function DocPane({ reviewId, doc, title, citations, highlights, empty, pages }: {
  reviewId: string;
  doc: Doc;
  title: string;
  citations: Citation[]; // the pages this finding points at
  highlights: Highlight[];
  empty?: string; // shown above the page when there is no quote
  pages: number;
}) {
  const url = fileUrl(reviewId, doc);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState(""); // the document did not open
  const [drawError, setDrawError] = useState(""); // this page did not draw. Another page may
  const [page, setPage] = useState(citations[0]?.page ?? 1);
  const [zoomIdx, setZoomIdx] = useState(startZoom);
  const [laidOut, setLaidOut] = useState(0);
  const onSized = useCallback(() => setLaidOut((n) => n + 1), []);
  const [width, setWidth] = useState(0);
  const view = useRef<HTMLDivElement>(null);
  const first = useRef<HTMLDivElement>(null);
  const placed = useRef("");
  const searchId = useId();

  // New finding: go to its page. The key lists every cited page so a changed list also moves the view.
  const citeKey = citations.map((c) => c.page).join(",");
  useEffect(() => { setPage(citations[0]?.page ?? 1); }, [citeKey, doc]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let live = true;
    setPdf(null); setError("");
    loadPdf(url).then((d) => { if (live) setPdf(d); }, () => { if (live) setError("This document could not be opened."); });
    return () => { live = false; };
  }, [url]);

  useEffect(() => {
    const el = view.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(Math.floor(el.clientWidth - 2)));
    ro.observe(el);
    setWidth(Math.floor(el.clientWidth - 2));
    return () => ro.disconnect();
  }, []);

  const total = pdf?.numPages ?? pages;
  const go = (p: number) => setPage(Math.min(Math.max(1, p), Math.max(1, total)));
  const onError = useCallback((m: string) => setDrawError(m), []);
  useEffect(() => { setDrawError(""); }, [page, pdf]);
  const here = highlights.filter((h) => h.page === page);
  const boxes = here.flatMap((h) => h.boxes);

  // Bring the first highlight into view when the page or the finding changes.
  useEffect(() => {
    const v = view.current, h = first.current;
    if (!v) return;
    if (!h) {
      // Nothing to point at: show the top of the page once, past its left margin. Zooming then keeps the reader's place.
      const key = `${page}|${citeKey}`;
      if (v.scrollWidth <= v.clientWidth || placed.current === key) return;
      placed.current = key;
      v.scrollTo({ top: 0, left: v.scrollWidth * 0.08 });
      return;
    }
    const dv = v.getBoundingClientRect(), dh = h.getBoundingClientRect();
    // Leave room for the clause number on the left, but not at the price of cutting the quote on the right.
    const lead = Math.max(8, Math.min(56, v.clientWidth - dh.width - 10));
    v.scrollTo({ top: v.scrollTop + (dh.top - dv.top) - v.clientHeight / 3, left: Math.max(0, v.scrollLeft + (dh.left - dv.left) - lead) });
  }, [page, pdf, citeKey, boxes.length, laidOut]);

  const [searchOpen, setSearchOpen] = useState(false);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  useEffect(() => { setHits(null); setQ(""); setSearchError(""); }, [reviewId, doc]);

  async function submitSearch(e: FormEvent) {
    e.preventDefault();
    if (!q.trim()) { setHits(null); return; }
    setSearching(true); setSearchError("");
    try { setHits(await searchDoc(reviewId, doc, q.trim())); } catch (err) { setSearchError(err instanceof Error ? err.message : "Search failed."); }
    setSearching(false);
  }

  const cited = [...new Set(citations.map((c) => c.page))];
  const zoom = ZOOMS[zoomIdx] ?? 1;

  return (
    <section className="doc-pane" aria-label={title}>
      <div className="doc-bar">
        <h3>{title}</h3>
        <button className="btn small" onClick={() => go(page - 1)} disabled={page <= 1} aria-label={`${title}: previous page`}>&lsaquo;</button>
        <label className="page-jump">
          <span className="sr-only">Page number</span>
          <input type="number" min={1} max={total} value={page} onChange={(e) => go(Number(e.target.value) || 1)} aria-label={`${title}: page number`} />
          <span className="muted small">of {total}</span>
        </label>
        <button className="btn small" onClick={() => go(page + 1)} disabled={page >= total} aria-label={`${title}: next page`}>&rsaquo;</button>
        <span className="doc-gap" />
        <button className="btn small" onClick={() => setZoomIdx((i) => Math.max(0, i - 1))} disabled={zoomIdx === 0} aria-label={`${title}: zoom out`}>&minus;</button>
        <span className="sr-only" aria-live="polite">{title} at {Math.round(zoom * 100)}%</span>
        <button className="btn small" onClick={() => setZoomIdx((i) => Math.min(ZOOMS.length - 1, i + 1))} disabled={zoomIdx === ZOOMS.length - 1} aria-label={`${title}: zoom in`}>+</button>
        <button className="btn small" onClick={() => setSearchOpen((o) => !o)} aria-expanded={searchOpen} aria-controls={`${searchId}-form`}>Search</button>
      </div>
      {searchOpen && <form id={`${searchId}-form`} className="doc-search" onSubmit={submitSearch} role="search" aria-label={`${title}: search`}>
        <label htmlFor={searchId} className="sr-only">Search {title}</label>
        <input id={searchId} type="search" autoFocus placeholder="Search this document" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn small" disabled={searching}>{searching ? "Searching" : "Find"}</button>
      </form>}
      {searchOpen && searchError && <p className="form-error small">{searchError}</p>}
      {searchOpen && hits && (
        hits.length === 0 ? <p className="small muted">No matches for &ldquo;{q}&rdquo;.</p> : (
          <ul className="plain hits" aria-label="Search results">
            {hits.slice(0, 30).map((h, i) => (
              <li key={i}><button className="hit" onClick={() => setPage(h.page)}><strong>Page {h.page}</strong> <span className="muted">{h.snippet}</span></button></li>
            ))}
          </ul>
        )
      )}
      {empty && <p className="doc-empty" role="note">{empty}</p>}
      {cited.length > 1 && (
        <div className="row cited" role="group" aria-label={`${title}: pages that are quoted`}>
          <span className="small muted">Quoted on</span>
          {cited.map((p) => <button key={p} className="btn small" aria-pressed={p === page} onClick={() => setPage(p)}>page {p}</button>)}
        </div>
      )}
      <div className="doc-view" ref={view} tabIndex={0} role="region" aria-label={`${title}, page ${page}`}>
        {error || drawError ? <p className="form-error pad">{error || drawError}</p> : !pdf ? <Loading what="Opening document" /> : (
          <PdfPage doc={pdf} pageNumber={page} width={Math.max(120, Math.floor(width * zoom))} onError={onError} onSized={onSized}>
            {boxes.map((b, i) => (
              <div
                key={i}
                ref={i === 0 ? first : undefined}
                className="hl"
                style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }}
              />
            ))}
          </PdfPage>
        )}
      </div>
      {citations.filter((c) => c.page === page && c.quote).map((c, i) => (
        <blockquote key={i} className={boxes.length ? "sr-only" : "quote"}><span className="small muted">Quoted words, page {c.page}</span><br />&ldquo;{c.quote}&rdquo;</blockquote>
      ))}
      {highlights.length > 0 && boxes.length === 0 && citations.some((c) => c.page === page) && (
        <p className="small muted">The exact place could not be marked on this page. The quote is shown instead.</p>
      )}
    </section>
  );
}
