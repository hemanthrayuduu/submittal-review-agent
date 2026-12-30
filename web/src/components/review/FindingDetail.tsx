import { useEffect, useMemo, useRef, useState } from "react";
import type { Action, Citation, Doc, Finding, Highlight, Review } from "../../api";
import { getHighlights } from "../../client";
import { DocPane } from "../pdf/DocPane";
import { StatusBadge } from "../StatusBadge";
import { ActionPanel, describeAction, type Mode } from "./ActionPanel";
import { groupOf } from "../../logic/findings";

const WHY: Record<string, string> = { not_met: "Why it fails", cannot_verify: "Why we can\u2019t verify it", met: "Why it passes" };

export function FindingDetail({ review, finding, action, readOnly, mode, setMode, onAgree, onSave, onUndo }: {
  review: Review;
  finding: Finding;
  action: Action | undefined;
  readOnly: boolean;
  mode: Mode;
  setMode: (m: Mode) => void;
  onAgree: () => void;
  onSave: (a: Action) => void;
  onUndo: () => void;
}) {
  // Agreeing replaces the button that had the focus. Put it on the new finding, so a keyboard keeps its place.
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (document.activeElement === document.body) heading.current?.focus({ preventScroll: true }); }, []);
  const [highlights, setHighlights] = useState<Highlight[]>([]);
  const [hlProblem, setHlProblem] = useState("");
  useEffect(() => {
    let live = true;
    setHighlights([]); setHlProblem("");
    getHighlights(review.id, finding.requirement_id).then(
      (h) => { if (live) setHighlights(h); },
      (e: unknown) => { if (live) setHlProblem(e instanceof Error ? e.message : "Could not mark the quoted words."); },
    );
    return () => { live = false; };
  }, [review.id, finding.requirement_id]);

  const by = (doc: Doc): Citation[] => finding.citations.filter((c) => c.doc === doc);
  const hasSheet = by("submittal").length > 0;
  const hasDrawings = by("drawings").length > 0;
  const [second, setSecond] = useState<Doc>("submittal");
  useEffect(() => { setSecond(!hasSheet && hasDrawings ? "drawings" : "submittal"); }, [finding.requirement_id, hasSheet, hasDrawings]);

  // Where only one document fits, the data sheet comes first: the spec's own words are already quoted above.
  const [front, setFront] = useState<"spec" | "second">("second");
  const docs = useRef<HTMLDivElement>(null);
  const show = (doc: Doc) => {
    if (doc !== "spec") setSecond(doc);
    setFront(doc === "spec" ? "spec" : "second");
    // Each document carries its own copy of the switch, so the focus moves to the one now on screen.
    requestAnimationFrame(() => docs.current?.querySelector<HTMLElement>(`:scope > ${doc === "spec" ? "section" : "div"} .doc-switch [aria-pressed="true"]`)?.focus());
  };
  const switcher = (
    <div className="doc-switch" role="group" aria-label="Document to show">
      <button className="btn small" aria-pressed={front === "spec"} onClick={() => show("spec")}>Spec</button>
      <button className="btn small" aria-pressed={front === "second" && second === "submittal"} onClick={() => show("submittal")}>Data sheet</button>
      {hasDrawings && <button className="btn small" aria-pressed={front === "second" && second === "drawings"} onClick={() => show("drawings")}>Drawings</button>}
    </div>
  );

  const group = groupOf(finding.status);
  const specPages = review.files.spec?.pages ?? 1;
  const secondFile = review.files[second];
  const secondCites = by(second);
  const hl = useMemo(() => (d: Doc) => highlights.filter((h) => h.doc === d), [highlights]);

  return (
    <article className="detail" aria-label={`Finding ${finding.clause}`}>
      <header className="detail-head">
        <div>
          <div className="clause">Clause {finding.clause}</div>
          <h2 ref={heading} tabIndex={-1}>{finding.name}</h2>
        </div>
        <StatusBadge status={finding.status} />
      </header>
      {finding.flagged && (
        <div className="flagged" role="note"><strong>Look harder at this one.</strong> {finding.flagged}</div>
      )}
      {finding.critical && <p className="small"><span className="chip">Holds up approval</span> This can&rsquo;t be verified, and the spec needs it.</p>}
      <div className="requirement">
        {finding.context && <div className="small muted">{finding.context}</div>}
        <p>{finding.requirement}</p>
      </div>

      <div className="verdict">
      <section className="why">
        <h3>{WHY[group]}</h3>
        <p>{finding.reason || "No reason was given."}</p>
        <p className="tiny muted">
          {finding.by_numbers ? "Settled by arithmetic, not by a model. " : ""}
          {finding.attempts > 1 ? `Checked ${finding.attempts} times. ` : ""}
        </p>
      </section>

      {readOnly ? (
        <p className="decided-line">{action ? describeAction(action).replace(/^You /, "The reviewer ") : "No action was recorded on this finding."}</p>
      ) : (
        <ActionPanel finding={finding} action={action} mode={mode} setMode={setMode} onAgree={onAgree} onSave={onSave} onUndo={onUndo} />
      )}
      </div>

      <div className="docs" ref={docs} data-front={front}>
        <DocPane
          reviewId={review.id} doc="spec" title="Spec" pages={specPages} switcher={switcher}
          citations={by("spec")} highlights={hl("spec")}
          empty={by("spec").length === 0 ? "No spec page was recorded for this clause. Showing the start of the spec." : undefined}
        />
        <div>
          {hasSheet && hasDrawings && (
            <div className="row seg" role="group" aria-label="Second document">
              <button className="btn small" aria-pressed={second === "submittal"} onClick={() => setSecond("submittal")}>Data sheet</button>
              <button className="btn small" aria-pressed={second === "drawings"} onClick={() => setSecond("drawings")}>Drawings</button>
            </div>
          )}
          {secondFile ? (
            <DocPane
              reviewId={review.id} doc={second} title={second === "drawings" ? "Drawings" : "Data sheet"} pages={secondFile.pages} switcher={switcher}
              citations={secondCites} highlights={hl(second)}
              empty={secondCites.length === 0 ? (second === "submittal" ? "The data sheet has nothing on this. There is no quote to show. You can still search it." : "The drawings have nothing on this.") : undefined}
            />
          ) : (
            <section className="doc-pane"><div className="doc-bar"><h3>Data sheet</h3>{switcher}</div><p className="doc-empty">This document is not available for this review.</p></section>
          )}
        </div>
      </div>
      {hlProblem && <p className="small muted">{hlProblem}</p>}

    </article>
  );
}