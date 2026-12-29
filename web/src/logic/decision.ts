import type { Action, Outcome, Status, Verdict } from "../api";

export const OUTCOME_LABEL: Record<Outcome, string> = {
  approved: "Approved",
  approved_as_noted: "Approved as noted",
  revise_and_resubmit: "Revise and resubmit",
  rejected: "Rejected",
};
/** What the outcome tells the contractor to do, for people who don't know the trade's words. */
export const OUTCOME_MEANS: Record<Outcome, string> = {
  approved: "Can be installed",
  approved_as_noted: "Can be installed if the notes are followed",
  revise_and_resubmit: "Send it again with better documents",
  rejected: "Send a different product",
};
export const OUTCOMES: Outcome[] = ["approved", "approved_as_noted", "revise_and_resubmit", "rejected"];

export const EDIT_STATUSES: Status[] = ["MET", "NOT_MET", "CANNOT_VERIFY"];

/** Agree needs no reason. Edit and dismiss need one line of reason, and edit needs the new status. */
export function actionProblem(a: Action): string | null {
  if (a.action === "agree") return null;
  if (!a.reason || !a.reason.trim()) {
    return a.action === "edit" ? "Add a one line reason for the change." : "Add a one line reason for dismissing.";
  }
  if (/[\r\n]/.test(a.reason.trim())) return "Keep the reason to one line.";
  if (a.action === "edit" && !a.status) return "Choose the new status.";
  return null;
}

/** Cleans an action for sending: trims the reason and drops fields the action does not use. */
export function cleanAction(a: Action): Action {
  const out: Action = { requirement_id: a.requirement_id, action: a.action };
  if (a.action === "edit" && a.status) out.status = a.status;
  if (a.action !== "agree") out.reason = (a.reason ?? "").trim();
  return out;
}

export function approvalProblem(reviewer: string, actions: Action[]): string | null {
  if (!reviewer.trim()) return "Enter your name first.";
  for (const a of actions) {
    const p = actionProblem(a);
    if (p) return p;
  }
  return null;
}

/** The body sent to POST /decision. Actions keep the order the reviewer worked in. */
export function buildVerdict(outcome: Outcome, reviewer: string, actions: Action[]): Verdict {
  return { outcome, reviewer: reviewer.trim(), actions: actions.map(cleanAction) };
}
