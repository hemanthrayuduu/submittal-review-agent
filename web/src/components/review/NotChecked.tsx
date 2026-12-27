import { useEffect, useRef } from "react";
import type { Review } from "../../api";

export function NotChecked({ items, open, onClose }: { items: Review["not_checked"]; open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="nc-title">
      <div className="dialog-body">
        <h2 id="nc-title">Not checked here, and why</h2>
        {items.length === 0 ? <p className="muted">Every requirement in this section was checked.</p> : (
          <ul className="plain not-checked">
            {items.map((n, i) => (
              <li key={i}><span className="clause">{n.clause}</span> <strong>{n.name}</strong><div className="muted">{n.why}</div></li>
            ))}
          </ul>
        )}
        <div className="row end"><button className="btn primary" onClick={onClose} autoFocus>Close</button></div>
      </div>
    </dialog>
  );
}
