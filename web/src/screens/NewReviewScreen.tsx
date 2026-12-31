import { useMemo, useState, type FormEvent } from "react";
import type { Section } from "../api";
import { createReview, getProject, getSections } from "../client";
import { ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { go, href } from "../router";

export function NewReviewScreen({ projectId }: { projectId: string }) {
  const project = useAsync(() => getProject(projectId), `p:${projectId}`);
  const sections = useAsync(() => getSections(projectId), `s:${projectId}`);
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState<Section | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const matches = useMemo(() => {
    if (sections.value.state !== "ready") return [];
    const q = query.trim().toLowerCase();
    const all = sections.value.data;
    return (q ? all.filter((s) => `${s.number} ${s.title}`.toLowerCase().includes(q)) : all).slice(0, 60);
  }, [sections.value, query]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const file = form.get("submittal");
    if (!(file instanceof File) || file.size === 0) { setError("Choose the product data sheet PDF."); return; }
    if (chosen) form.set("section", chosen.number); else form.delete("section");
    setBusy(true); setError("");
    try {
      const { id } = await createReview(projectId, form);
      go("reviews", id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the review.");
      setBusy(false);
    }
  }

  if (project.value.state === "loading") return <div className="page"><Loading what="Loading project" /></div>;
  if (project.value.state === "error") return <div className="page"><ErrorBox title="Could not load this project" message={project.value.message} onRetry={project.reload} /></div>;

  return (
    <div className="page narrow">
      <div className="crumbs"><a href={href()}>Projects</a> / <a href={href("projects", projectId)}>{project.value.data.name}</a></div>
      <h1>New review</h1>
      <form className="panel form stack" onSubmit={submit} noValidate>
        <label className="field">Product data sheet (the submittal)
          <input type="file" name="submittal" accept="application/pdf,.pdf" required />
          <span className="hint">The contractor&rsquo;s PDF for one product.</span>
        </label>

        <label className="tick">
          <input type="checkbox" name="named_product" value="true" />
          <span>This is the exact product named on the drawings
            <span className="hint small">A schedule in the spec counts too. Details missing from the data sheet are then listed for you to confirm, instead of sending it back. A failed requirement still rejects it.</span>
          </span>
        </label>

        <fieldset className="field-set">
          <legend>Spec section</legend>
          {chosen ? (
            <div className="chosen row">
              <span><strong>{chosen.number}</strong> {chosen.title} <span className="muted small">(spec page {chosen.page})</span></span>
              <button type="button" className="btn small" onClick={() => setChosen(null)}>Change</button>
            </div>
          ) : (
            <>
              <label className="field">
                <span className="sr-only">Search sections</span>
                <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by number or name, for example 08 53 13 or windows" />
              </label>
              {sections.value.state === "loading" && <Loading what="Loading sections" />}
              {sections.value.state === "error" && <ErrorBox title="Could not load sections" message={sections.value.message} onRetry={sections.reload} />}
              {sections.value.state === "ready" && (
                matches.length === 0 ? <p className="muted">No section matches &ldquo;{query}&rdquo;.</p> : (
                  <ul className="plain section-list" aria-label="Spec sections">
                    {matches.map((s) => (
                      <li key={`${s.number}-${s.page}`}>
                        <button type="button" className="section-pick" onClick={() => setChosen(s)}>
                          <strong>{s.number}</strong> <span>{s.title}</span> <span className="muted small">page {s.page}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )
              )}
              <p className="hint muted small">Leave this empty and the tool will find the section for you from the data sheet.</p>
            </>
          )}
        </fieldset>

        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="row">
          <button className="btn primary" disabled={busy}>{busy ? "Uploading" : chosen ? "Start review" : "Find the section and start review"}</button>
          <a className="btn quiet" href={href("projects", projectId)}>Cancel</a>
        </div>
      </form>
    </div>
  );
}
