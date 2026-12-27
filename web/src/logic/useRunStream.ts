import { useEffect, useRef, useState } from "react";
import type { ReviewEvent } from "../api";
import { eventsUrl } from "../client";
import { foldEvent, foldEvents, type RunState } from "./events";

const IDLE_MS = 12000;

export interface Stream { run: RunState; connected: boolean; ended: number }

/**
 * Follows a review's server-sent events. Starts from the events already known, then asks for
 * only what is newer. If the stream drops it reconnects with ?after=<last seq>.
 * `ended` counts how many times the server said the run is idle, so the caller can reload the review.
 */
export function useRunStream(reviewId: string, initial: ReviewEvent[], active: boolean, restartKey: number): Stream {
  const [run, setRun] = useState<RunState>(() => foldEvents(initial));
  const [connected, setConnected] = useState(true);
  const [ended, setEnded] = useState(0);
  const last = useRef(run.lastSeq);
  last.current = run.lastSeq;

  // New events from a reloaded review are folded in; old ones are ignored by seq.
  useEffect(() => { setRun((r) => foldEvents(initial, r)); }, [initial]);

  useEffect(() => {
    if (!active) return;
    let source: EventSource | null = null;
    let timer: number | undefined;
    let closed = false;
    let delay = 1000;
    let idle: number | undefined;
    // A proxy can drop a stream without telling the browser. If nothing arrives for a while, open it again.
    // The server sends a ping every 8 seconds, and after a reconnect it replays only what is newer than ?after=.
    const watch = () => {
      window.clearTimeout(idle);
      idle = window.setTimeout(() => { source?.close(); open(); }, IDLE_MS);
    };

    const open = () => {
      source = new EventSource(eventsUrl(reviewId, last.current));
      watch();
      source.onopen = () => { setConnected(true); delay = 1000; watch(); };
      source.onmessage = (m: MessageEvent<string>) => {
        watch();
        try { setRun((r) => foldEvent(r, JSON.parse(m.data) as ReviewEvent)); } catch { /* ignore a broken line */ }
      };
      source.addEventListener("ping", watch);
      source.addEventListener("end", () => { closed = true; window.clearTimeout(idle); source?.close(); setEnded((n) => n + 1); });
      source.onerror = () => {
        if (closed) return;
        source?.close();
        window.clearTimeout(idle);
        setConnected(false);
        timer = window.setTimeout(open, delay);
        delay = Math.min(delay * 2, 8000);
      };
    };
    open();
    return () => { closed = true; source?.close(); window.clearTimeout(timer); window.clearTimeout(idle); };
  }, [reviewId, active, restartKey]);

  return { run, connected, ended };
}
