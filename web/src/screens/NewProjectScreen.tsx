import { useState, type FormEvent } from "react";
import { AiNote } from "../components/AiNote";
import { createProject } from "../client";
import { go, href } from "../router";

export function NewProjectScreen() {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!name.trim()) { setError("Give the project a name."); return; }
    const spec = form.get("spec");
    if (!(spec instanceof File) || spec.size === 0) { setError("Choose the spec PDF."); return; }
    const drawings = form.get("drawings");
    if (drawings instanceof File && drawings.size === 0) form.delete("drawings");
    form.set("name", name.trim());
    setBusy(true); setError("");
    try {
      const p = await createProject(form);
      go("projects", p.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the project.");
      setBusy(false);
    }
  }

  return (
    <div className="page narrow">
      <div className="crumbs"><a href={href()}>Projects</a></div>
      <h1>New project</h1>
      <p className="muted">A project is one building. Its spec is read once, then every product data sheet is checked against it.</p>
      <form className="panel form stack" onSubmit={submit} noValidate>
        <label className="field">Project name
          <input type="text" name="name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" required />
        </label>
        <label className="field">Spec PDF
          <input type="file" name="spec" accept="application/pdf,.pdf" required />
          <span className="hint">The full project manual. Large files are fine. It is read on the server.</span>
        </label>
        <label className="field">Drawings PDF (optional)
          <input type="file" name="drawings" accept="application/pdf,.pdf" />
          <span className="hint">Used only where a requirement refers to the drawings.</span>
        </label>
        <AiNote />
        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="row">
          <button className="btn primary" disabled={busy}>{busy ? "Uploading, this can take a minute" : "Create project"}</button>
          <a className="btn quiet" href={href()}>Cancel</a>
        </div>
      </form>
    </div>
  );
}
