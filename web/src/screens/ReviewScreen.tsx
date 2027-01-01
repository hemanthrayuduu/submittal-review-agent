import { useEffect, useMemo, useState } from "react";
import type { Action, Outcome, Review } from "../api";
import { HOME, sendDecision } from "../client";
import { OutcomeStamp } from "../components/OutcomeStamp";
import type { Mode } from "../components/review/ActionPanel";
import { DecisionBar } from "../components/review/DecisionBar";
import { FindingDetail } from "../components/review/FindingDetail";
import { FindingList } from "../components/review/FindingList";
import { NotChecked } from "../components/review/NotChecked";
import { useReviewKeys } from "../components/review/useReviewKeys";
import { approvalProblem, buildVerdict } from "../logic/decision";
import { firstGroup, groupFindings, groupOf, walkOrder, type Group } from "../logic/findings";
import { go, href } from "../router";

const key = (id: string) => `review-actions:${id}`;
function loadSaved(id: string): { actions: Record<string, Action>; reviewer: string } {
  try {
    const raw = JSON.parse(localStorage.getItem(key(id)) ?? "null") as { actions?: Record<string, Action>; reviewer?: string } | null;
    return { actions: raw?.actions ?? {}, reviewer: raw?.reviewer ?? "" };
  } catch { return { actions: {}, reviewer: "" }; }
}

export function ReviewScreen({ review }: { review: Review }) {
  const decided = review.status === "decided" && review.verdict !== null;
  const groups = useMemo(() => groupFindings(review.findings), [review.findings]);
  const order = useMemo(() => walkOrder(groups), [groups]);
  const saved = useMemo(() => loadSaved(review.id), [review.id]);

  // After a decision the record on the server is what counts.
  const recorded = useMemo(() => Object.fromEntries((review.verdict?.actions ?? []).map((a) => [a.requirement_id, a])), [review.verdict]);
  const [actions, setActions] = useState<Record<string, Action>>(saved.actions);
  const shown = decided ? recorded : actions;

  const [tab, setTab] = useState<Group>(firstGroup(groups));
  const [selected, setSelected] = useState<string | null>(order[0]?.requirement_id ?? null);
  const [mode, setMode] = useState<Mode>(null);
  const [outcome, setOutcome] = useState<Outcome>(review.verdict?.outcome ?? review.draft?.outcome ?? "revise_and_resubmit");
  const [reviewer, setReviewer] = useState(saved.reviewer);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notChecked, setNotChecked] = useState(false);
  const [announce, setAnnounce] = useState("");

  useEffect(() => {
    if (decided) return;
    try { localStorage.setItem(key(review.id), JSON.stringify({ actions, reviewer })); } catch { /* storage may be off */ }
  }, [actions, reviewer, decided, review.id]);

  const finding = review.findings.find((f) => f.requirement_id === selected) ?? null;
  const select = (id: string) => {
    const f = review.findings.find((x) => x.requirement_id === id);
    if (f) setTab(groupOf(f.status));
    setSelected(id); setMode(null);
  };
  const move = (d: number) => {
    const i = order.findIndex((f) => f.requirement_id === selected);
    const n = order[Math.min(order.length - 1, Math.max(0, i + d))];
    if (n) select(n.requirement_id);
  };

  const record = (a: Action) => setActions((cur) => ({ ...cur, [a.requirement_id]: a }));
  const agree = () => {
    if (!finding || decided) return;
    record({ requirement_id: finding.requirement_id, action: "agree" });
    setAnnounce(`Agreed with ${finding.clause}.`);
    move(1);
  };
  const undo = () => { if (finding) setActions((cur) => { const c = { ...cur }; delete c[finding.requirement_id]; return c; }); };

  useReviewKeys({
    next: () => move(1), prev: () => move(-1), agree,
    edit: () => { if (finding && !decided) setMode("edit"); },
    dismiss: () => { if (finding && !decided) setMode("dismiss"); },
  }, true);

  async function approve() {
    if (mode) { setError("Save or cancel the change you have open first."); return; }
    const list = Object.values(actions);
    const problem = approvalProblem(reviewer, list);
    if (problem) { setError(problem); return; }
    setBusy(true); setError("");
    try {
      await sendDecision(review.id, buildVerdict(outcome, reviewer, list));
      try { localStorage.removeItem(key(review.id)); } catch { /* ignore */ }
      go("reviews", review.id, "letter");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the decision.");
      setBusy(false);
    }
  }

  const p = review.product;
  const shownOutcome = review.verdict?.outcome ?? review.draft?.outcome ?? null;
  const name = p ? [p.manufacturer, p.product].filter(Boolean).join(" ") : "";

  return (
    <div className="review-shell">
      <header className="review-head">
        <div>
          <div className="crumbs"><a href={href()}>{HOME}</a> / <a href={href("projects", review.project.id)}>{review.project.name}</a></div>
          <h1>{name || review.files.submittal?.name || "Submittal"}</h1>
          <div className="muted">{review.section ? `Checked by AI against spec section ${review.section.number} ${review.section.title}` : "Section not set"}</div>
          {review.draft && !decided && (
            <details className="draft-why">
              <summary>Why the draft says {review.draft.outcome.replace(/_/g, " ")}</summary>
              <p>{review.draft.rule}</p>
              {review.draft.because.length > 0 && <p className="small muted">Because of clauses: {review.draft.because.join(", ")}</p>}
              {p?.summary && <p className="small muted">About the product: {p.summary}</p>}
            </details>
          )}
        </div>
        <div className="head-right">
          {shownOutcome && <OutcomeStamp outcome={shownOutcome} decided={decided} />}
          <button className="btn small" onClick={() => setNotChecked(true)}>What was not checked ({review.not_checked.length})</button>
        </div>
      </header>
      {decided && review.verdict && <div className="banner" role="status">Decided by {review.verdict.reviewer}. This review is read only.</div>}

      {review.findings.length === 0 ? (
        <div className="state panel"><h2>No findings</h2><p>Nothing was checked in this review. See the list of what was not checked and why.</p></div>
      ) : (
        <div className="review-body">
          <aside className="review-left" aria-label="Findings">
            <FindingList groups={groups} tab={tab} onTab={(g) => { setTab(g); const f = groups[g][0]; if (f) select(f.requirement_id); else { setSelected(null); setMode(null); } }} selected={selected} onSelect={select} actions={shown} />
            <p className="small muted keys">Keys: j and k move, a agree, e edit, d dismiss.</p>
          </aside>
          <section className="review-right">
            {finding ? (
              <FindingDetail
                key={finding.requirement_id}
                review={review} finding={finding} action={shown[finding.requirement_id]} readOnly={decided}
                mode={mode} setMode={setMode} onAgree={agree} onSave={record} onUndo={undo}
              />
            ) : <p className="muted pad">Choose a finding.</p>}
          </section>
        </div>
      )}
      <DecisionBar review={review} outcome={outcome} setOutcome={setOutcome} reviewer={reviewer} setReviewer={setReviewer}
        touched={Object.keys(actions).length} total={review.findings.length} busy={busy} error={error} onApprove={approve} />
      <div className="sr-only" aria-live="polite">{announce}</div>
      <NotChecked items={review.not_checked} open={notChecked} onClose={() => setNotChecked(false)} />
    </div>
  );
}
