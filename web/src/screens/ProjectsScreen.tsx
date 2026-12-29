import { DEMO, getProjects } from "../client";
import { Empty, ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { ReviewRow, isOpen } from "../components/ReviewRow";
import { formatDay, plural } from "../logic/format";
import { href } from "../router";

export function ProjectsScreen() {
  const { value, reload } = useAsync(getProjects, "projects");
  return (
    <div className="page">
      <div className="page-head">
        <h1>Projects</h1>
        {!DEMO && <a className="btn primary" href={href("projects", "new")}>New project</a>}
      </div>
      {DEMO && <p className="notice">This tool gives an architect a first check of a product before it is installed. It compares the data sheet with the project spec, clause by clause, and drafts an outcome. A person decides. <strong>Open a review to see the evidence and decide it yourself.</strong> The project and the products are made up, and the reviews were recorded earlier.</p>}
      {value.state === "loading" && <Loading what="Loading projects" />}
      {value.state === "error" && <ErrorBox title="Could not load projects" message={value.message} onRetry={reload} />}
      {value.state === "ready" && value.data.length === 0 && (
        <Empty title="No projects yet">
          <p>A project holds one building&rsquo;s specification. Add the spec PDF and you can start reviewing product data sheets against it.</p>
          <a className="btn primary" href={href("projects", "new")}>Create the first project</a>
        </Empty>
      )}
      {value.state === "ready" && value.data.length > 0 && (
        <ul className="plain stack">
          {value.data.map((p) => {
            const open = p.reviews.filter(isOpen).length;
            const done = p.reviews.length - open;
            return (
              <li key={p.id} className="panel project-card">
                <div className="project-head">
                  <div>
                    <h2><a href={href("projects", p.id)}>{p.name}</a></h2>
                    <div className="muted small">Added {formatDay(p.created_at)}. Spec: {plural(p.spec.pages, "page")}{p.drawings ? `, drawings: ${plural(p.drawings.pages, "page")}` : ""}</div>
                  </div>
                  <div className="counts">
                    <span><strong>{open}</strong> open</span>
                    <span><strong>{done}</strong> finished</span>
                  </div>
                </div>
                {p.reviews.length === 0 ? (
                  <p className="muted small">No reviews yet. <a href={href("projects", p.id, "new-review")}>Start one</a>.</p>
                ) : (
                  <ul className="plain review-list">
                    {p.reviews.slice(0, 3).map((r) => <ReviewRow key={r.id} review={r} />)}
                  </ul>
                )}
                <div className="row project-foot">
                  {!DEMO && <a className="btn small" href={href("projects", p.id, "new-review")}>New review</a>}
                  {p.reviews.length > 3 && <a href={href("projects", p.id)}>All {p.reviews.length} reviews</a>}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
