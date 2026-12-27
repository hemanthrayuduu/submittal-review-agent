import type { Status } from "../api";
import { STATUS_LABEL, groupOf } from "../logic/findings";

const PATHS: Record<string, string> = {
  not_met: "M5 5l6 6M11 5l-6 6", // cross
  cannot_verify: "M6.2 6.2a1.9 1.9 0 113 1.5c-.8.6-1.2.9-1.2 1.8M8 11.4v.2", // question mark
  met: "M4.5 8.3l2.4 2.4 4.6-5", // tick
};

export function StatusBadge({ status, label }: { status: Status | null; label?: string }) {
  if (status === null) return <span className="status neutral">Waiting</span>;
  const g = groupOf(status);
  return (
    <span className={`status ${g}`}>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        {g === "not_met" ? <circle cx="8" cy="8" r="7" fill="currentColor" /> : g === "cannot_verify" ? <rect x="1.2" y="1.2" width="13.6" height="13.6" rx="3" fill="none" stroke="currentColor" strokeWidth="1.6" /> : <circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" strokeWidth="1.6" />}
        <path d={PATHS[g]} fill="none" stroke={g === "not_met" ? "var(--panel)" : "currentColor"} strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {label ?? STATUS_LABEL[status]}
    </span>
  );
}
