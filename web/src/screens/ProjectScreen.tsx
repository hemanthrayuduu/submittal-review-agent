import { DEMO, HOME, getProject } from "../client";
import { DeleteProject } from "../components/DeleteProject";
import { Empty, ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { ReviewRow, isOpen } from "../components/ReviewRow";
import { formatDay, plural } from "../logic/format";
import { href } from "../router";

export function ProjectScreen({ id }: { id: string }) {
  const { value, reload } = useAsync(() => getProject(id), id);
  if (value.state === "loading") return <div className="page"><Loading what="Loading project" /></div>;
  if (value.state === "error") return <div className="page"><ErrorBox title="Could not load this project" message={value.message} onRetry={reload} /></div>;
  const p = value.data;
  const open = p.reviews.filter(isOpen);
  const done = p.reviews.filter((r) => !isOpen(r));
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="crumbs"><a href={href()}>{HOME}</a></div>
          <h1>{p.name}</h1>
          <div className="muted small">Added {formatDay(p.created_at)}. Spec: {plural(p.spec.pages, "page")}, {p.spec.name}{p.drawings ? `. Drawings: ${plural(p.drawings.pages, "page")}` : ""}</div>
        </div>
        {!DEMO && <a className="btn primary" href={href("projects", p.id, "new-review")}>New review</a>}
      </div>
      {p.reviews.length === 0 && (
        <Empty title="No reviews yet">
          <p>Upload a contractor&rsquo;s product data sheet to check it against this spec.</p>
          <a className="btn primary" href={href("projects", p.id, "new-review")}>Start a review</a>
        </Empty>
      )}
      {open.length > 0 && (<section className="stack"><h2>Open ({open.length})</h2><ul className="plain panel review-list roomy">{open.map((r) => <ReviewRow key={r.id} review={r} />)}</ul></section>)}
      {done.length > 0 && (<section className="stack spaced"><h2>Finished ({done.length})</h2><ul className="plain panel review-list roomy">{done.map((r) => <ReviewRow key={r.id} review={r} />)}</ul></section>)}
      {!DEMO && <DeleteProject project={p} />}
    </div>
  );
}
