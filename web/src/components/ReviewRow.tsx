import type { ReviewStatus, ReviewSummary } from "../api";
import { OUTCOME_LABEL } from "../logic/decision";
import { formatDate } from "../logic/format";
import { href } from "../router";

export const REVIEW_STATUS_LABEL: Record<ReviewStatus, string> = {
  running: "Running",
  stopped: "Stopped",
  waiting: "Waiting for your decision",
  decided: "Decided",
  failed: "Failed",
};

export const isOpen = (r: ReviewSummary) => r.status !== "decided";

export function ReviewRow({ review }: { review: ReviewSummary }) {
  return (
    <li className="review-row">
      <a className="review-link" href={href("reviews", review.id)}>
        <span className="review-title">{review.title}</span>
        <span className="muted small">{review.section || "Section not set yet"}</span>
      </a>
      <span className="muted small review-date">{formatDate(review.created_at)}</span>
      <span className={`review-status ${review.status}`}>
        {REVIEW_STATUS_LABEL[review.status]}
        {review.outcome && <span className="muted"> ({review.status === "decided" ? "" : "draft: "}{OUTCOME_LABEL[review.outcome].toLowerCase()})</span>}
      </span>
    </li>
  );
}
