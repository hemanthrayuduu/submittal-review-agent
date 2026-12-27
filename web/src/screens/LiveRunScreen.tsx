import { useEffect, useState } from "react";
import type { Review } from "../api";
import { getReview, resumeReview, stopReview } from "../client";
import { StatusBadge } from "../components/StatusBadge";
import { STEPS, checkedCount, wasSkipped, type StepState } from "../logic/events";
import { money, plural } from "../logic/format";
import { useRunStream } from "../logic/useRunStream";
import { href } from "../router";

const STEP_MARK: Record<StepState, string> = { waiting: "Waiting", running: "Working", done: "Done", error: "Failed", stopped: "Stopped" };

export function LiveRunScreen({ review, onReload }: { review: Review; onReload: () => void }) {
  const [live, setLive] = useState(review);
  const [status, setStatus] = useState(review.status);
  const [restart, setRestart] = useState(0);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [freshEvents, setFreshEvents] = useState(review.events);
  const { run, connected, ended } = useRunStream(review.id, freshEvents, status === "running", restart);

  const refresh = async () => {
    try {
      const r = await getReview(review.id);
      setProblem("");
      setLive(r);
      setStatus(r.status);
      setFreshEvents(r.events);
      if (r.status === "waiting" || r.status === "decided") onReload();
      return r;
    } catch (e) { setProblem(e instanceof Error ? e.message : "Could not check the review."); return null; }
  };

  // The server says "end" when the run goes idle. Look at the review again to see why.
  // The stream is closed by then, so keep trying: nothing else would ever update this page.
  useEffect(() => {
    if (ended === 0) return;
    let timer: number | undefined, delay = 1000, live = true;
    const look = async () => {
      if ((await refresh()) || !live) return;
      timer = window.setTimeout(look, delay);
      delay = Math.min(delay * 2, 15000);
    };
    void look();
    return () => { live = false; window.clearTimeout(timer); };
  }, [ended]); // eslint-disable-line react-hooks/exhaustive-deps
  // A stopped or failed marker in the stream also means the status changed.
  useEffect(() => { if (run.stopped && status === "running") void refresh(); }, [run.stopped]); // eslint-disable-line react-hooks/exhaustive-deps
  // The product and section are known once the data sheet is read and scoped.
  useEffect(() => { if (run.steps.scope === "done" && !live.product) void refresh(); }, [run.steps.scope]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (run.finished && status === "running") void refresh(); }, [run.finished]); // eslint-disable-line react-hooks/exhaustive-deps

  async function act(kind: "stop" | "resume") {
    setBusy(true); setProblem("");
    try {
      await (kind === "stop" ? stopReview(review.id) : resumeReview(review.id));
      if (kind === "resume") { setStatus("running"); setRestart((n) => n + 1); }
      await refresh();
    } catch (e) { setProblem(e instanceof Error ? e.message : "That did not work."); }
    setBusy(false);
  }

  const title = live.product ? `${live.product.manufacturer} ${live.product.product}`.trim() || live.product.document_name : "New submittal";
  const failed = status === "failed";
  const stopped = status === "stopped";
  const running = status === "running";
  const error = failed ? live.error || run.error || "The review failed." : "";
  const list = run.order.map((id) => run.findings[id]).filter((f): f is NonNullable<typeof f> => !!f);
  const checked = checkedCount(run);

  return (
    <div className="page wide">
      <div className="crumbs"><a href={href()}>Projects</a> / <a href={href("projects", review.project.id)}>{review.project.name}</a></div>
      <div className="page-head">
        <div>
          <h1>{running ? "Reviewing" : stopped ? "Review stopped" : failed ? "Review failed" : "Review"}: {title}</h1>
          <div className="muted">{live.section ? `${live.section.number} ${live.section.title}` : "Finding the spec section"}</div>
        </div>
        <div className="row">
          {running && <button className="btn" onClick={() => act("stop")} disabled={busy}>Stop</button>}
          {(stopped || failed) && <button className="btn primary" onClick={() => act("resume")} disabled={busy}>{failed ? "Try again from where it stopped" : "Resume"}</button>}
        </div>
      </div>

      {error && <div className="state error" role="alert"><h2>The review stopped with an error</h2><p>{error}</p></div>}
      {problem && <div className="form-error" role="alert">{problem}</div>}
      {stopped && <p className="notice">Stopped by a person. Findings so far are kept. Resume to carry on.</p>}
      {running && !connected && <p className="notice" role="status">Connection lost. Reconnecting and picking up where it left off.</p>}

      <div className="live-grid">
        <section className="panel pad" aria-label="Steps">
          <h2>Steps</h2>
          <ol className="plain steps" aria-live="polite">
            {STEPS.map(({ step, label }) => {
              const st = run.steps[step];
              const skipped = wasSkipped(run, step);
              const extra = step === "check" && run.scoped > 0 ? ` (${checked} of ${run.scoped})` : "";
              return (
                <li key={step} className={`step ${skipped ? "skipped" : st}`}>
                  <span className="step-mark" aria-hidden="true">{st === "done" ? "\u2713" : st === "running" ? <span className="spinner" /> : st === "error" ? "!" : st === "stopped" ? "\u2161" : skipped ? "\u2013" : "\u2022"}</span>
                  <span>{label}{extra}<span className="sr-only">: {skipped ? "Skipped" : STEP_MARK[st]}</span></span>
                  {skipped && <span className="muted small step-note">Not used in this review</span>}
                  {run.stepNote[step] && st !== "waiting" && <span className="muted small step-note">{run.stepNote[step]}</span>}
                </li>
              );
            })}
          </ol>
          <dl className="facts">
            <div><dt>Cost so far</dt><dd>{money(run.cost || live.cost)}</dd></div>
            <div><dt>Model calls</dt><dd>{run.calls || live.calls}</dd></div>
            <div><dt>Retries</dt><dd>{run.retries}</dd></div>
          </dl>
          <p className="muted small">These are drafts. A person decides at the end.</p>
        </section>

        <section className="panel pad" aria-label="Findings so far">
          <h2>Findings so far{run.scoped > 0 ? ` (${checked} of ${run.scoped})` : ""}</h2>
          {list.length === 0 ? (
            <p className="muted">{running ? "Findings appear here as each check finishes." : "No findings yet."}</p>
          ) : (
            <ul className="plain live-findings">
              {list.map((f) => (
                <li key={f.id} className="live-finding">
                  <span className="clause">{f.clause || "\u2013"}</span>
                  <span className="live-name">{f.name}</span>
                  <StatusBadge status={f.status} />
                  {(f.reason || f.note || f.retried || f.attempts > 1) && (
                    <span className="live-detail muted small">
                      {f.reason}
                      {(f.note || f.retried || f.attempts > 1) && <span className="tiny"> {[f.note, f.attempts > 1 ? `${plural(f.attempts, "attempt")}` : ""].filter(Boolean).join(". ")}</span>}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      {status === "waiting" && <p><a className="btn primary" href={href("reviews", review.id)}>Open the review</a></p>}
    </div>
  );
}
