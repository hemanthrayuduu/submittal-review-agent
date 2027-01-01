import { useRef, useState } from "react";
import type { Project } from "../api";
import { deleteProject } from "../client";
import { plural } from "../logic/format";
import { go } from "../router";

/** Asks once more, and says what will be lost, because nothing can bring it back. */
export function DeleteProject({ project }: { project: Project }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const opener = useRef<HTMLButtonElement>(null);

  async function remove() {
    setBusy(true); setError("");
    try {
      await deleteProject(project.id);
      go();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the project.");
      setBusy(false);
    }
  }
  function keep() {
    setAsking(false); setError("");
    requestAnimationFrame(() => opener.current?.focus());
  }

  if (!asking) return <p className="delete-project"><button ref={opener} className="btn" onClick={() => setAsking(true)}>Delete project</button></p>;
  const reviews = project.reviews.length;
  return (
    <section className="delete-project panel pad stack" aria-labelledby="delete-title" onKeyDown={(e) => { if (e.key === "Escape" && !busy) keep(); }}>
      <h2 id="delete-title">Delete {project.name}?</h2>
      <p>
        This removes its uploaded files{reviews > 0 ? ` and ${plural(reviews, "review")}, with the decisions and letters` : ""}. There is no undo.
        {reviews > 0 && " Download any letter you want to keep first."}
        {project.reviews.some((r) => r.status === "running") && " A review that is still running is stopped."}
      </p>
      <p className="small muted">Copies outside this app stay where they are, such as letters you downloaded and anything the AI service keeps under its own terms.</p>
      {error && <div className="form-error" role="alert">{error}</div>}
      <div className="row">
        <button className="btn" onClick={keep} disabled={busy} autoFocus>Keep it</button>
        <button className="btn danger" onClick={remove} disabled={busy}>{busy ? "Deleting" : "Delete for good"}</button>
      </div>
    </section>
  );
}
