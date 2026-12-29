import type { Finding, Review } from "../api";
import { groupOf } from "../logic/findings";

/** The check shown first: a clear failure with words to point at in both documents, short enough to read at a glance. */
export function pickExample(reviews: Review[]): { review: Review; finding: Finding } | null {
  const all = reviews.flatMap((review) => review.findings
    .filter((f) => f.status === "NOT_MET" && ["spec", "submittal"].every((d) => f.citations.some((c) => c.doc === d)))
    .map((finding) => ({ review, finding })));
  const size = (f: Finding) => f.requirement.length + f.reason.length;
  return all.sort((a, b) => Number(b.finding.by_numbers) - Number(a.finding.by_numbers) || size(a.finding) - size(b.finding))[0] ?? null;
}

/** What the tool found, in one line. */
export function found(r: Review): string {
  const total = r.findings.length;
  const failed = r.findings.filter((f) => groupOf(f.status) === "not_met").length;
  const open = r.findings.filter((f) => groupOf(f.status) === "cannot_verify").length;
  const notes = r.findings.filter((f) => f.status === "MET_WITH_NOTE").length;
  if (failed) return `Fails ${failed} of ${total} requirements`;
  if (open) return `Leaves ${open} of ${total} requirements unanswered`;
  if (notes) return `Meets all ${total}, with ${notes === 1 ? "a note" : `${notes} notes`}`;
  return `Meets all ${total} requirements`;
}
