import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

// The worker is bundled with the app. Fonts and decoders are copied to /pdfjs by scripts/copy-pdfjs-assets.mjs.
pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
const base = `${import.meta.env.BASE_URL}pdfjs/`;

const cache = new Map<string, { promise: Promise<PDFDocumentProxy>; task: { destroy: () => Promise<void> } }>();
const KEEP = 4;

/**
 * Opens a PDF by range requests: only the pages that are drawn are fetched.
 * disableAutoFetch stops pdf.js from quietly downloading a 50 MB file in the background.
 */
export function loadPdf(url: string): Promise<PDFDocumentProxy> {
  const hit = cache.get(url);
  if (hit) { cache.delete(url); cache.set(url, hit); return hit.promise; }
  const task = pdfjs.getDocument({
    url,
    disableAutoFetch: true,
    disableStream: true,
    rangeChunkSize: 131072,
    standardFontDataUrl: `${base}standard_fonts/`,
    cMapUrl: `${base}cmaps/`,
    cMapPacked: true,
    wasmUrl: `${base}wasm/`,
    iccUrl: `${base}iccs/`,
  });
  const entry = { promise: task.promise, task };
  cache.set(url, entry);
  task.promise.catch(() => cache.delete(url));
  while (cache.size > KEEP) {
    const oldest = cache.keys().next().value;
    if (oldest === undefined) break;
    const old = cache.get(oldest);
    cache.delete(oldest);
    void old?.task.destroy();
  }
  return entry.promise;
}
