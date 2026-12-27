import { useEffect, useRef, useState, type ReactNode } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";

/** Draws exactly one page, as wide as `width` css pixels. Children sit on top, in page coordinates (0 to 1). */
export function PdfPage({ doc, pageNumber, width, children, onError, onSized }: {
  doc: PDFDocumentProxy; pageNumber: number; width: number; children?: ReactNode; onError: (m: string) => void; onSized?: () => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    let task: { cancel: () => void; promise: Promise<unknown> } | null = null;
    (async () => {
      try {
        const page = await doc.getPage(pageNumber);
        if (cancelled || !canvas.current || width < 20) return;
        const natural = page.getViewport({ scale: 1 });
        const scale = width / natural.width;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const viewport = page.getViewport({ scale: scale * dpr });
        const el = canvas.current;
        el.width = Math.floor(viewport.width);
        el.height = Math.floor(viewport.height);
        setSize({ w: width, h: natural.height * scale });
        onSized?.();
        task = page.render({ canvas: el, viewport });
        await task.promise;
      } catch (e) {
        if (cancelled) return;
        const name = (e as { name?: string }).name;
        if (name === "RenderingCancelledException") return;
        onError("This page could not be drawn.");
      }
    })();
    return () => { cancelled = true; task?.cancel(); };
  }, [doc, pageNumber, width, onError, onSized]);

  return (
    <div className="pdf-page" style={{ width: size?.w ?? width, height: size?.h ?? width * 1.294 }}>
      <canvas ref={canvas} style={{ width: "100%", height: "100%" }} />
      {size && <div className="pdf-overlay">{children}</div>}
    </div>
  );
}
