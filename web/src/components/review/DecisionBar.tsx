import { useRef } from "react";
import type { Outcome, Review } from "../../api";
import { DEMO } from "../../client";
import { OUTCOMES, OUTCOME_LABEL, OUTCOME_MEANS } from "../../logic/decision";
import { formatDate } from "../../logic/format";
import { href } from "../../router";

export function DecisionBar({ review, outcome, setOutcome, reviewer, setReviewer, touched, total, busy, error, onApprove }: {
  review: Review;
  outcome: Outcome;
  setOutcome: (o: Outcome) => void;
  reviewer: string;
  setReviewer: (s: string) => void;
  touched: number;
  total: number;
  busy: boolean;
  error: string;
  onApprove: () => void;
}) {
  const name = useRef<HTMLInputElement>(null);
  if (review.verdict) {
    return (
      <footer className="decision decided">
        <div>
          <strong>Outcome: {OUTCOME_LABEL[review.verdict.outcome].toLowerCase()}</strong>
          <div className="muted small">Decided by {review.verdict.reviewer} on {formatDate(review.verdict.decided_at)}. This review is read only.</div>
        </div>
        <a className="btn primary" href={href("reviews", review.id, "letter")}>Open the letter</a>
      </footer>
    );
  }
  const draft = review.draft?.outcome;
  const changed = draft && draft !== outcome;
  return (
    <footer className="decision">
      {error && <div className="field-error decision-error" role="alert">{error}</div>}
      <div className="decision-fields">
        <label className="field">Outcome
          <select value={outcome} onChange={(e) => setOutcome(e.target.value as Outcome)}>
            {OUTCOMES.map((o) => <option key={o} value={o}>{OUTCOME_LABEL[o]}{o === draft ? " (draft)" : ""}</option>)}
          </select>
        </label>
        <label className="field">Your name
          <input ref={name} type="text" value={reviewer} onChange={(e) => setReviewer(e.target.value)} autoComplete="name" placeholder={DEMO ? "Any name will do" : "Goes on the letter"} aria-invalid={error && !reviewer.trim() ? true : undefined} />
        </label>
      </div>
      <div className="decision-note small muted">
        {changed ? <span><strong>Different from the draft ({OUTCOME_LABEL[draft].toLowerCase()}).</strong> </span> : null}
        <strong>{OUTCOME_LABEL[outcome]}:</strong> {OUTCOME_MEANS[outcome].toLowerCase()}. You have answered {touched} of {total} findings, and can confirm now or answer more first. Nothing is sent: you get a letter to edit.
      </div>
      <div className="decision-go">
        <button className="btn primary big" disabled={busy} onClick={() => { if (!reviewer.trim()) name.current?.focus(); onApprove(); }}>
          {busy ? "Saving" : "Confirm and draft letter"}
        </button>
      </div>
    </footer>
  );
}
