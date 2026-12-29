import { describe, expect, it } from "vitest";
import type { Action, Finding, ReviewEvent } from "../api";
import { compareClauses, groupFindings, walkOrder, firstGroup } from "./findings";
import { actionProblem, approvalProblem, buildVerdict } from "./decision";
import { emptyRun, foldEvent, foldEvents, checkedCount, wasSkipped } from "./events";
import { safeHref } from "./safe";
import { parseInline, parseMarkdown } from "./markdown";
import { missedText, spreadOf } from "./evals";
import type { EvalRun, Scorecard } from "../api";

const f = (over: Partial<Finding>): Finding => ({
  requirement_id: "r", clause: "2.01", name: "n", requirement: "", context: "", kind: "performance",
  status: "MET", critical: false, reason: "", citations: [], attempts: 1, flagged: "", by_numbers: false, ...over,
});

describe("grouping and order of findings", () => {
  const list = [
    f({ requirement_id: "a", clause: "2.03.A.10", status: "MET" }),
    f({ requirement_id: "b", clause: "2.03.A.2", status: "NOT_MET" }),
    f({ requirement_id: "c", clause: "2.01", status: "CANNOT_VERIFY" }),
    f({ requirement_id: "d", clause: "2.05", status: "NOT_MET", flagged: "check the units" }),
    f({ requirement_id: "e", clause: "2.02", status: "MET_WITH_NOTE" }),
    f({ requirement_id: "g", clause: "2.09", status: "CANNOT_VERIFY", critical: true }),
  ];
  it("puts not met first, can't verify second, met last", () => {
    const g = groupFindings(list);
    expect(g.not_met.map((x) => x.requirement_id)).toEqual(["d", "b"]); // flagged first
    expect(g.cannot_verify.map((x) => x.requirement_id)).toEqual(["g", "c"]); // critical first
    expect(g.met.map((x) => x.requirement_id)).toEqual(["e", "a"]); // note counts as met
    expect(walkOrder(g).map((x) => x.requirement_id)).toEqual(["d", "b", "g", "c", "e", "a"]);
  });
  it("sorts clauses by number, not by letters", () => {
    expect(compareClauses("2.03.A.2", "2.03.A.10")).toBeLessThan(0);
    expect(compareClauses("2.03", "2.03.A")).toBeLessThan(0);
    expect(compareClauses("2.03.A.1", "2.03.B.1")).toBeLessThan(0);
  });
  it("opens the first tab that has something in it", () => {
    expect(firstGroup(groupFindings([f({ status: "MET" })]))).toBe("met");
    expect(firstGroup(groupFindings([]))).toBe("not_met");
  });
});

describe("reasons and the decision payload", () => {
  const act = (o: Partial<Action>): Action => ({ requirement_id: "r1", action: "agree", ...o });
  it("agree needs no reason, edit and dismiss do", () => {
    expect(actionProblem(act({}))).toBeNull();
    expect(actionProblem(act({ action: "dismiss" }))).not.toBeNull();
    expect(actionProblem(act({ action: "dismiss", reason: "   " }))).not.toBeNull();
    expect(actionProblem(act({ action: "edit", status: "MET" }))).not.toBeNull();
    expect(actionProblem(act({ action: "edit", reason: "Sheet page 4 says so" }))).not.toBeNull(); // no status
    expect(actionProblem(act({ action: "edit", status: "MET", reason: "Sheet page 4 says so" }))).toBeNull();
    expect(actionProblem(act({ action: "dismiss", reason: "line one\nline two" }))).not.toBeNull();
  });
  it("needs a reviewer name before approving", () => {
    expect(approvalProblem("  ", [])).not.toBeNull();
    expect(approvalProblem("Sam Ortiz", [])).toBeNull();
    expect(approvalProblem("Sam Ortiz", [act({ action: "dismiss" })])).not.toBeNull();
  });
  it("builds the payload with the chosen outcome, trimmed", () => {
    const v = buildVerdict("revise_and_resubmit", "  Sam Ortiz ", [
      act({ requirement_id: "a" }),
      act({ requirement_id: "b", action: "edit", status: "MET", reason: " ok per page 4 " }),
      act({ requirement_id: "c", action: "dismiss", reason: "Not for this product", status: "MET" }),
    ]);
    expect(v).toEqual({
      outcome: "revise_and_resubmit",
      reviewer: "Sam Ortiz",
      actions: [
        { requirement_id: "a", action: "agree" },
        { requirement_id: "b", action: "edit", status: "MET", reason: "ok per page 4" },
        { requirement_id: "c", action: "dismiss", reason: "Not for this product" },
      ],
    });
  });
});

describe("folding the event stream", () => {
  const ev = (seq: number, o: Partial<ReviewEvent>): ReviewEvent => ({ seq, step: "check", state: "start", ...o });
  const events: ReviewEvent[] = [
    ev(1, { step: "intake", state: "start" }),
    ev(2, { step: "intake", state: "done", cost: 0.1, calls: 1 }),
    ev(3, { step: "scope", state: "done", requirements: [{ id: "r1", clause: "2.01", name: "One" }, { id: "r2", clause: "2.02", name: "Two" }] }),
    ev(4, { step: "check", state: "done", id: "r1", status: "NOT_MET", reason: "no", attempt: 1, cost: 0.3, calls: 4 }),
    ev(5, { step: "check", state: "retry", id: "r2", attempt: 1 }),
    ev(6, { step: "check", state: "done", id: "r2", status: "MET", reason: "yes", attempt: 2 }),
  ];
  it("tracks steps, findings, retries and cost", () => {
    const s = foldEvents(events);
    expect(s.steps.intake).toBe("done");
    expect(s.scoped).toBe(2);
    expect(checkedCount(s)).toBe(2);
    expect(s.findings["r1"]?.status).toBe("NOT_MET");
    expect(s.findings["r2"]).toMatchObject({ status: "MET", attempts: 2, retried: true });
    expect(s.retries).toBe(1);
    expect(s.cost).toBe(0.3);
    expect(s.lastSeq).toBe(6);
  });
  it("ignores events it has already seen after a reconnect", () => {
    const once = foldEvents(events);
    const again = foldEvents(events.slice(2), once);
    expect(again).toBe(once);
    expect(foldEvent(once, events[3]!)).toBe(once);
  });
  it("marks a stop and clears it on restart", () => {
    let s = foldEvents([ev(1, { step: "run", state: "stopped" })]);
    expect(s.stopped).toBe(true);
    s = foldEvent(s, ev(2, { step: "check", state: "start" }));
    expect(s.stopped).toBe(false);
    expect(emptyRun().stopped).toBe(false);
  });
  it("does not mark a step done because one requirement finished", () => {
    const s = foldEvents(events);
    expect(s.steps.check).toBe("running");
    const next = foldEvent(s, ev(7, { step: "critique", state: "start" }));
    expect(next.steps.check).toBe("done");
    expect(next.steps.critique).toBe("running");
  });
  it("shows a running step as stopped when a person stops the run", () => {
    const s = foldEvent(foldEvents(events), ev(7, { step: "run", state: "stopped" }));
    expect(s.steps.check).toBe("stopped");
  });
  it("keeps the draft outcome", () => {
    const s = foldEvent(emptyRun(), ev(1, { step: "decide", state: "done", outcome: "rejected" }));
    expect(s.outcome).toBe("rejected");
    expect(s.finished).toBe(true);
  });
});

describe("untrusted text", () => {
  it("only lets safe link schemes through", () => {
    expect(safeHref("https://example.com/a")).toBe("https://example.com/a");
    expect(safeHref("mailto:a@b.co")).toBe("mailto:a@b.co");
    expect(safeHref("javascript:alert(1)")).toBeNull();
    expect(safeHref(" JaVaScRiPt:alert(1)")).toBeNull();
    expect(safeHref("data:text/html;base64,AAA")).toBeNull();
    expect(safeHref("//evil.example/x")).toBeNull();
  });
  it("drops unsafe markdown links but keeps their words", () => {
    expect(parseInline("[click](javascript:void)")).toEqual([{ t: "text", v: "click" }]);
    expect(parseInline("[ok](https://x.org)")[0]).toMatchObject({ t: "link", href: "https://x.org/" });
  });
});

describe("the letter preview", () => {
  it("keeps the line breaks that the PDF keeps", () => {
    expect(parseMarkdown("**A:** 1  \n**B:** 2\nand more")).toEqual([{ t: "p", c: [
      { t: "strong", c: [{ t: "text", v: "A:" }] }, { t: "text", v: " 1\n" },
      { t: "strong", c: [{ t: "text", v: "B:" }] }, { t: "text", v: " 2 and more" },
    ] }]);
  });
  it("shows a sign that was set aside as plain text", () => {
    const shown = parseInline("size \\#4 \\*not bold\\* \\[x\\]").map((n) => (n.t === "text" ? n.v : `<${n.t}>`)).join("");
    expect(shown).toBe("size #4 *not bold* [x]");
  });
});

describe("eval numbers", () => {
  const card = (o: Partial<Scorecard>): Scorecard => ({
    cases: 5, errors: 0, false_approvals: 0, bad_products: 2, false_approval_rate: null, outcome_accuracy: null,
    finding_recall: null, finding_precision: null, same_article_recall: null, requirement_recall: null,
    evidence_on_page: null, official_score: null, cost_per_review: null, seconds_per_review: null, missed: [], ...o,
  });
  const run = (repeats: Scorecard[]): EvalRun => ({ name: "r", set: "gate", setup: "x", written: "", overall: card({}), repeats });
  it("never turns not measured into zero in the spread", () => {
    const s = spreadOf(run([card({ finding_recall: 0.5 }), card({ finding_recall: null }), card({ finding_recall: 0.7 })]), "finding_recall");
    expect(s).toEqual({ min: 0.5, max: 0.7, measured: 2, total: 3 });
    expect(spreadOf(run([card({}), card({})]), "finding_recall")).toBeNull();
    expect(spreadOf(run([card({ finding_recall: 0.5 })]), "finding_recall")).toBeNull();
  });
});

describe("a missed case in plain words", () => {
  it("names the outcomes the way the rest of the app does", () => {
    expect(missedText("easy-rr-door: expected revise_and_resubmit, got approved_as_noted"))
      .toBe("easy-rr-door: expected revise and resubmit, got approved as noted");
  });
  it("says so when a review did not finish", () => {
    expect(missedText("easy-rr-door: expected rejected, got None")).toBe("easy-rr-door: expected rejected, got no result");
  });
  it("leaves a line it does not know alone", () => {
    expect(missedText("approved_case: broke")).toBe("approved_case: broke");
  });
});

describe("a step this review does not need", () => {
  const ev = (seq: number, step: ReviewEvent["step"], state: ReviewEvent["state"]) => ({ seq, step, state }) as ReviewEvent;
  it("shows as skipped once a later step begins, not as waiting forever", () => {
    const before = foldEvents([ev(1, "intake", "start")]);
    expect(wasSkipped(before, "drawings")).toBe(false);
    const after = foldEvent(before, ev(2, "scope", "start"));
    expect(wasSkipped(after, "drawings")).toBe(true);
    expect(wasSkipped(after, "decide")).toBe(false);
  });
});
