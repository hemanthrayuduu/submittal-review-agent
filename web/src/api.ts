// The contract with the server. submittal_review/api/app.py is the other side of it.

export type Status = "MET" | "NOT_MET" | "CANNOT_VERIFY" | "MET_WITH_NOTE";
export type Outcome = "approved" | "approved_as_noted" | "revise_and_resubmit" | "rejected";
export type Doc = "spec" | "submittal" | "drawings";
/** running: steps are working. stopped: by a person, can resume. waiting: for a person's decision. */
export type ReviewStatus = "running" | "stopped" | "waiting" | "decided" | "failed";

export interface FileInfo { name: string; pages: number }

export interface ReviewSummary {
  id: string;
  title: string; // maker and product once known, the file name before that
  section: string; // "08 53 13 Vinyl windows", or ""
  created_at: string; // ISO time
  status: ReviewStatus;
  outcome: Outcome | null; // the draft while waiting, the person's once decided
}

export interface Project {
  id: string;
  name: string;
  created_at: string;
  spec: FileInfo;
  drawings: FileInfo | null;
  reviews: ReviewSummary[]; // newest first
}

export interface Section { number: string; title: string; page: number }

export interface Citation { doc: Doc; page: number; quote: string } // page is the PDF page, from 1

export interface Finding {
  requirement_id: string;
  clause: string; // "2.03.A.1"
  name: string;
  requirement: string; // the clause text as printed
  context: string; // titles and parent clauses above it, "PERFORMANCE > Air infiltration"
  kind: "performance" | "material" | "manufacturer" | "warranty" | "certification";
  status: Status;
  critical: boolean; // a can't verify that holds up approval
  reason: string;
  citations: Citation[];
  attempts: number; // 1 to 3
  flagged: string; // why a person should look harder, or ""
  by_numbers: boolean; // settled by arithmetic, not by a model
}

export interface Draft { outcome: Outcome; rule: string; because: string[] } // because: clauses

export interface Action {
  requirement_id: string;
  action: "agree" | "edit" | "dismiss";
  status?: Status; // for edit
  reason?: string; // needed for edit and dismiss
}

export interface Verdict { outcome: Outcome; reviewer: string; actions: Action[] }

export interface ReviewEvent {
  seq: number;
  step: "intake" | "requirements" | "claims" | "drawings" | "scope" | "check" | "critique" | "settle" | "decide" | "run";
  state: "start" | "done" | "retry" | "error" | "stopped";
  note?: string;
  id?: string; // requirement, for check, critique and settle
  attempt?: number;
  status?: Status; // check done
  reason?: string;
  verdict?: "keep" | "retry" | "downgrade" | "unread"; // critique done
  requirements?: { id: string; clause: string; name: string }[]; // scope done: everything that will be checked
  outcome?: Outcome; // decide done
  rule?: string;
  cost?: number; // dollars so far
  calls?: number;
}

export interface Review {
  id: string;
  project: { id: string; name: string };
  section: { number: string; title: string } | null;
  product: { manufacturer: string; product: string; product_type: string; document_name: string; summary: string } | null;
  status: ReviewStatus;
  error: string; // plain message when failed
  draft: Draft | null;
  verdict: (Verdict & { decided_at: string }) | null;
  findings: Finding[];
  not_checked: { clause: string; name: string; why: string }[];
  events: ReviewEvent[]; // everything so far
  files: Record<Doc, FileInfo | null>;
  cost: number;
  calls: number;
  seconds: number;
}

export interface Highlight extends Citation { boxes: [number, number, number, number][] } // x0 y0 x1 y1, fractions of the page

export interface Hit { page: number; snippet: string }

export interface Scorecard {
  cases: number;
  errors: number;
  false_approvals: number;
  bad_products: number;
  false_approval_rate: number | null; // 0 to 1, like every rate here
  outcome_accuracy: number | null;
  finding_recall: number | null;
  finding_precision: number | null;
  same_article_recall: number | null;
  requirement_recall: number | null;
  evidence_on_page: number | null; // of the problems found, how many cite the page the label names
  official_score: number | null;
  cost_per_review: number | null;
  seconds_per_review: number | null;
  missed: string[];
}

export interface EvalRun {
  name: string;
  set: "practice" | "benchmark" | "gate";
  setup: string; // "single" is the plain agent baseline
  written: string;
  overall: Scorecard;
  repeats: Scorecard[];
}

// GET  /api/projects                                      Project[]
// POST /api/projects            form: name, spec, drawings?   Project
// GET  /api/projects/:id                                  Project
// GET  /api/projects/:id/sections                         Section[]
// POST /api/projects/:id/reviews  form: submittal, section?   { id }
// GET  /api/reviews/:id                                   Review
// GET  /api/reviews/:id/events?after=<seq>                server-sent events, each a ReviewEvent. "event: ping" every 8 s, "event: end" when idle
// POST /api/reviews/:id/stop | /resume                    { status }
// POST /api/reviews/:id/decision  json: Verdict           { status }
// GET  /api/reviews/:id/files/:doc.pdf                    the PDF, with range requests
// GET  /api/reviews/:id/highlights/:requirement_id        Highlight[]
// GET  /api/reviews/:id/search?doc=&q=                    Hit[]
// GET  /api/reviews/:id/letter                            { markdown }   only once decided
// PUT  /api/reviews/:id/letter    json: { markdown }      { markdown }
// GET  /api/reviews/:id/letter.pdf                        PDF download
// GET  /api/evals                                         EvalRun[]
// Errors: status 4xx with { detail: string }. The text is safe to show.
