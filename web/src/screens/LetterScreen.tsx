import { useEffect, useState } from "react";
import type { Review } from "../api";
import { DEMO, HOME, getLetter, letterPdfUrl, saveLetter } from "../client";
import { LetterPreview } from "../components/LetterPreview";
import { ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { OUTCOME_LABEL } from "../logic/decision";
import { formatDate } from "../logic/format";
import { href } from "../router";

// Unsaved text is kept in this browser, so leaving the page by any link does not lose it.
const draftKey = (id: string) => `letter-draft:${id}`;
function readDraft(id: string): string | null { try { return localStorage.getItem(draftKey(id)); } catch { return null; } }
function keepDraft(id: string, text: string | null) {
  try { if (text === null) localStorage.removeItem(draftKey(id)); else localStorage.setItem(draftKey(id), text); } catch { /* storage may be off */ }
}

export function LetterScreen({ review }: { review: Review }) {
  const { value, reload } = useAsync(() => getLetter(review.id), `letter:${review.id}`);
  const [text, setText] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [ok, setOk] = useState(false);

  useEffect(() => {
    if (value.state === "ready") { setText(readDraft(review.id) ?? value.data.markdown); setSaved(value.data.markdown); }
  }, [value, review.id]);

  const dirty = text !== saved;
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function save() {
    setBusy(true); setProblem(""); setOk(false);
    try { const r = await saveLetter(review.id, text); setSaved(r.markdown); setOk(true); keepDraft(review.id, null); }
    catch (e) { setProblem(e instanceof Error ? e.message : "Could not save the letter."); }
    setBusy(false);
  }

  const v = review.verdict;
  return (
    <div className="page wide">
      <div className="crumbs"><a href={href()}>{HOME}</a> / <a href={href("projects", review.project.id)}>{review.project.name}</a> / <a href={href("reviews", review.id)}>Review</a></div>
      <div className="page-head">
        <div>
          <h1>Letter, draft</h1>
          <div className="muted">{v ? `Outcome: ${OUTCOME_LABEL[v.outcome].toLowerCase()}. Decided by ${v.reviewer} on ${formatDate(v.decided_at)}.` : "This review has no decision yet."}</div>
        </div>
        <div className="row">
          <a className="btn" href={href("reviews", review.id)}>Back to the review</a>
          {v && (DEMO
            ? <button className="btn primary" onClick={() => window.print()}>Print or save as PDF</button>
            : <a className="btn primary" href={letterPdfUrl(review.id)} download>Download PDF</a>)}
        </div>
      </div>
      <p className="notice">AI drafted the findings in this letter, so read it before you use it. The tool never sends it: edit it, download it and send it yourself.</p>
      {!v && <ErrorBox title="No letter yet" message="The letter is written once a person has decided. Open the review and confirm an outcome first." />}
      {v && value.state === "loading" && <Loading what="Loading the letter" />}
      {v && value.state === "error" && <ErrorBox title="Could not load the letter" message={value.message} onRetry={reload} />}
      {v && value.state === "ready" && (
        <div className="letter-grid">
          <section className="panel pad">
            <label className="field" htmlFor="letter-text">Letter text (Markdown)</label>
            <textarea id="letter-text" className="letter-text" value={text} onChange={(e) => { setText(e.target.value); setOk(false); keepDraft(review.id, e.target.value === saved ? null : e.target.value); }} spellCheck rows={24} />
            <div className="row letter-actions">
              <button className="btn primary" onClick={save} disabled={busy || !dirty}>{busy ? "Saving" : "Save letter"}</button>
              <span role="status" className="small muted">{dirty ? (DEMO ? "Unsaved changes." : "Unsaved changes. The PDF uses the saved text.") : ok ? "Saved." : "Saved text matches this page."}</span>
            </div>
            {problem && <div className="form-error" role="alert">{problem}</div>}
          </section>
          <section className="panel pad" aria-label="Preview">
            <h2>Preview</h2>
            <LetterPreview markdown={text} />
          </section>
        </div>
      )}
    </div>
  );
}
