import type { Finding, Outcome, Status, Verdict } from "../api";
import { OUTCOME_LABEL } from "../logic/decision";

// The demo has no server, so it writes the letter here. submittal_review/letter.py is the original, and
// letters.json holds both to the same text.

const OPENING: Record<Outcome, string> = {
  approved: "We reviewed this submittal against the project specification and take no exception to it.",
  approved_as_noted: "We reviewed this submittal against the project specification. It is approved with the notes below.",
  revise_and_resubmit: "We reviewed this submittal against the project specification. Please revise it and send it again with the items below.",
  rejected: "We reviewed this submittal against the project specification. It is rejected because it does not meet the requirements below.",
};
const SECTIONS: [Status, string][] = [
  ["NOT_MET", "Requirements not met"], ["CANNOT_VERIFY", "Information needed"], ["MET_WITH_NOTE", "Notes"],
];

export interface About { project: string; section: string; product: string; date: string }

export function draftLetter(about: About, findings: Finding[], verdict: Verdict): string {
  const kept = afterReview(findings, verdict);
  const lines = [
    "# Submittal review", "",
    `**Project:** ${line(about.project)}  `, `**Spec section:** ${line(about.section)}  `,
    `**Submitted product:** ${line(about.product)}  `, `**Date:** ${line(about.date)}  `,
    `**Outcome:** ${OUTCOME_LABEL[verdict.outcome]}`, "", OPENING[verdict.outcome], "",
  ];
  for (const [status, heading] of SECTIONS) {
    // Small gaps are for the reviewer, not for the contractor.
    const chosen = kept.filter((f) => f.status === status && (status !== "CANNOT_VERIFY" || f.critical));
    if (chosen.length) lines.push(`## ${heading}`, "", ...chosen.map(item), "");
  }
  lines.push(
    "This review covers conformance with the contract documents only. The contractor remains responsible for dimensions, quantities and coordination with other trades.",
    "", "An AI tool drafted the findings in this review. The person named below made the decision.",
    "", `Reviewed by ${line(verdict.reviewer)}`,
  );
  return lines.join("\n") + "\n";
}

/** The findings as the person left them. Dismissed ones are gone. */
function afterReview(findings: Finding[], verdict: Verdict): Finding[] {
  const actions = new Map(verdict.actions.map((a) => [a.requirement_id, a]));
  return findings.flatMap((f) => {
    const a = actions.get(f.requirement_id);
    if (a?.action === "dismiss") return [];
    if (a?.action !== "edit" || !a.status) return [f];
    return [{ ...f, status: a.status, reason: a.reason ?? "", critical: f.critical || a.status === "CANNOT_VERIFY" }];
  });
}

function item(f: Finding): string {
  const where = [...new Set(f.citations.map((c) => `${c.doc} page ${c.page}`))].join("; ");
  return `- **${f.clause}, ${line(f.name)}.** ${line(f.reason)}${where ? ` (${where})` : ""}`;
}

/** One line, free of Markdown signs. */
const line = (text: string) => text.trim().split(/\s+/).join(" ").replace(/([*_#`[\]])/g, "\\$1");
