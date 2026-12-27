import type { ReviewEvent, Status } from "../api";

export type StepName = Exclude<ReviewEvent["step"], "run">;
export const STEPS: { step: StepName; label: string }[] = [
  { step: "intake", label: "Reading the data sheet" },
  { step: "requirements", label: "Finding the requirements in the spec" },
  { step: "claims", label: "Listing what the data sheet claims" },
  { step: "drawings", label: "Looking at the drawings" },
  { step: "scope", label: "Deciding what to check" },
  { step: "check", label: "Checking each requirement" },
  { step: "critique", label: "Double checking the results" },
  { step: "settle", label: "Settling doubtful results" },
  { step: "decide", label: "Drafting the outcome" },
];

export type StepState = "waiting" | "running" | "done" | "error" | "stopped";

/** A step still waiting while a later one has begun was left out of this run, such as the drawings when there are none. */
export function wasSkipped(run: RunState, step: StepName): boolean {
  const i = STEPS.findIndex((s) => s.step === step);
  return run.steps[step] === "waiting" && STEPS.slice(i + 1).some((s) => run.steps[s.step] !== "waiting");
}

export interface LiveFinding {
  id: string;
  clause: string;
  name: string;
  status: Status | null; // null until its check finishes
  reason: string;
  attempts: number;
  retried: boolean; // a retry or a "retry" critique happened
  note: string; // small detail: how it was settled
}

export interface RunState {
  lastSeq: number;
  steps: Record<StepName, StepState>;
  stepNote: Partial<Record<StepName, string>>;
  findings: Record<string, LiveFinding>;
  order: string[]; // requirement ids in the order they were scoped or first seen
  scoped: number; // how many requirements will be checked, 0 until known
  retries: number;
  cost: number;
  calls: number;
  stopped: boolean;
  error: string;
  outcome: string | null;
  finished: boolean; // the run step reported done or decide finished
}

export function emptyRun(): RunState {
  const steps = {} as Record<StepName, StepState>;
  for (const s of STEPS) steps[s.step] = "waiting";
  return {
    lastSeq: 0, steps, stepNote: {}, findings: {}, order: [], scoped: 0, retries: 0,
    cost: 0, calls: 0, stopped: false, error: "", outcome: null, finished: false,
  };
}

function ensure(s: RunState, id: string, clause = "", name = ""): LiveFinding {
  let f = s.findings[id];
  if (!f) {
    f = { id, clause, name, status: null, reason: "", attempts: 0, retried: false, note: "" };
    s.findings[id] = f;
    s.order.push(id);
  }
  return f;
}

/** Adds one event. Pure: returns a new state. Events at or below lastSeq are ignored, so a reconnect cannot double count. */
export function foldEvent(prev: RunState, ev: ReviewEvent): RunState {
  if (ev.seq <= prev.lastSeq) return prev;
  const s: RunState = {
    ...prev,
    steps: { ...prev.steps },
    stepNote: { ...prev.stepNote },
    findings: Object.fromEntries(Object.entries(prev.findings).map(([k, v]) => [k, { ...v }])),
    order: [...prev.order],
    lastSeq: ev.seq,
  };
  if (typeof ev.cost === "number") s.cost = ev.cost;
  if (typeof ev.calls === "number") s.calls = ev.calls;

  if (ev.step === "run") {
    if (ev.state === "stopped") {
      s.stopped = true;
      for (const x of STEPS) if (s.steps[x.step] === "running") s.steps[x.step] = "stopped";
    }
    if (ev.state === "start") { s.stopped = false; s.error = ""; }
    if (ev.state === "error") s.error = ev.reason || ev.note || "The run failed.";
    if (ev.state === "done") s.finished = true;
    return s;
  }

  const step = ev.step;
  if (ev.note) s.stepNote[step] = ev.note;
  // Events that name a requirement are about one item, not the whole step.
  const item = !!ev.id && (step === "check" || step === "critique" || step === "settle");
  const idx = STEPS.findIndex((x) => x.step === step);
  switch (ev.state) {
    case "start":
      s.steps[step] = "running"; s.stopped = false;
      // A step that was working when a later one begins has finished.
      STEPS.slice(0, idx).forEach((x) => { if (s.steps[x.step] === "running") s.steps[x.step] = "done"; });
      break;
    case "done": if (!item) s.steps[step] = "done"; else if (s.steps[step] === "waiting") s.steps[step] = "running"; break;
    case "error": s.steps[step] = "error"; s.error = ev.note || s.error || "A step failed."; break;
    case "stopped": s.steps[step] = "stopped"; s.stopped = true; break;
    case "retry": s.retries += 1; break;
  }

  if (step === "scope" && ev.state === "done" && ev.requirements) {
    s.scoped = ev.requirements.length;
    for (const r of ev.requirements) ensure(s, r.id, r.clause, r.name);
  }
  if (ev.id && (step === "check" || step === "critique" || step === "settle")) {
    const f = ensure(s, ev.id);
    if (ev.attempt) f.attempts = Math.max(f.attempts, ev.attempt);
    if (ev.state === "retry") f.retried = true;
    if (step === "check" && ev.state === "done") {
      if (ev.status) f.status = ev.status;
      if (ev.reason) f.reason = ev.reason;
    }
    if (step === "critique" && ev.state === "done" && ev.verdict) {
      if (ev.verdict === "retry") { f.retried = true; f.note = "Checked again after a second look"; }
      else if (ev.verdict === "downgrade") f.note = "Made less certain after a second look";
      else if (ev.verdict === "unread") f.note = "The quote could not be found in the data sheet";
    }
    if (step === "settle" && ev.state === "done") {
      if (ev.status) f.status = ev.status;
      if (ev.reason) f.reason = ev.reason;
      f.note = "Settled after a second look";
    }
  }
  if (step === "decide" && ev.state === "done") {
    s.outcome = ev.outcome ?? s.outcome;
    s.finished = true;
    for (const x of STEPS) if (s.steps[x.step] === "running") s.steps[x.step] = "done";
  }
  return s;
}

export function foldEvents(events: ReviewEvent[], from: RunState = emptyRun()): RunState {
  return events.reduce(foldEvent, from);
}

/** How many scoped requirements have a result. */
export function checkedCount(s: RunState): number {
  return Object.values(s.findings).filter((f) => f.status !== null).length;
}
