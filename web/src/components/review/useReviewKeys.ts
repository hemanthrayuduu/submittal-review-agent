import { useEffect, useRef } from "react";

export interface Keys { next: () => void; prev: () => void; agree: () => void; edit: () => void; dismiss: () => void }

/**
 * j and k move, a agrees, e edits, d dismisses. Never while typing, and never with a modifier held.
 * A key held down only moves: agreeing also moves on, so a held "a" would agree with findings nobody read.
 */
export function useReviewKeys(keys: Keys, enabled: boolean) {
  const ref = useRef(keys);
  ref.current = keys;
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.closest("input, textarea, select, [contenteditable=''], [contenteditable='true'], dialog[open]") !== null)) return;
      const k = ref.current;
      if (e.key === "j") k.next();
      else if (e.key === "k") k.prev();
      else if (e.repeat) return;
      else if (e.key === "a") k.agree();
      else if (e.key === "e") k.edit();
      else if (e.key === "d") k.dismiss();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled]);
}
