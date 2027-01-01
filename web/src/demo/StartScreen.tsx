import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import type { EvalRun, Finding, Highlight, Outcome, Project, Review } from "../api";
import { fileUrl, getEvals, getHighlights, getProjects, getReview } from "../client";
import { OutcomeStamp } from "../components/OutcomeStamp";
import { ErrorBox, Loading } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { useAsync } from "../components/useAsync";
import { loadPdf } from "../components/pdf/loadPdf";
import { PdfPage } from "../components/pdf/PdfPage";
import { OUTCOME_LABEL, OUTCOME_MEANS } from "../logic/decision";
import { href } from "../router";
import { REPO } from "./links";
import { startOver } from "./request";
import { found, pickExample } from "./start";
import "./start.css";

interface Building { project: Project; reviews: Review[] }
interface Loaded { buildings: Building[]; example: { review: Review; finding: Finding; marks: Highlight[] } | null; evals: EvalRun[] }

async function load(): Promise<Loaded> {
  const buildings = await Promise.all((await getProjects()).map(async (project) => ({ project, reviews: await Promise.all(project.reviews.map((r) => getReview(r.id))) })));
  const picked = buildings.map((b) => pickExample(b.reviews)).find(Boolean) ?? null;
  const marks = picked ? await getHighlights(picked.review.id, picked.finding.requirement_id) : [];
  return { buildings, example: picked && { ...picked, marks }, evals: await getEvals() };
}

export default function StartScreen() {
  const { value, reload } = useAsync(load, "start");
  return (
    <div className="start">
      <header className="start-head">
        <h1>Is this the product the architect asked for?</h1>
        <p>Before a contractor installs anything, from a floor tile to a solar panel, they send its data sheet to the architect for approval. That package is called a <dfn>submittal</dfn>. Someone has to check it against the project&rsquo;s written requirements, line by line.</p>
        <p>This tool uses AI to do that first check, and shows the evidence for every line. AI can be wrong, so a person still decides.</p>
      </header>
      {value.state === "loading" && <Loading what="Loading the recorded reviews" />}
      {value.state === "error" && <ErrorBox title="Could not load the demo" message={value.message} onRetry={reload} />}
      {value.state === "ready" && <Body {...value.data} />}
    </div>
  );
}

const ABOUT: Record<string, string> = {
  "distribution-center": "A very large warehouse with solar panels on its roof. The submittals cover the solar equipment, the rooftop cooling units and the main switchboard.",
  library: "A small public building. The submittals cover bathroom fans and floor tiles.",
};

function Body({ buildings, example, evals }: Loaded) {
  const bench = evals.find((e) => e.set === "benchmark" && e.setup === "graph")?.overall;
  return (
    <>
      {example && <Example {...example} />}

      <section>
        <h2>{buildings.reduce((n, b) => n + b.reviews.length, 0)} submittals to try</h2>
        <p className="muted">The buildings, makers and products are made up. The reviews are real answers from the tool, recorded earlier.</p>
        {buildings.map((b) => <Submittals key={b.project.id} {...b} />)}
      </section>

      <div className="start-pair">
        <section>
          <h2>What you do in a review</h2>
          <ol className="steps">
            <li><strong>Read a finding.</strong> The tool says why it passes, fails or can&rsquo;t be checked, and marks the words in both documents.</li>
            <li><strong>Agree with it, change it or dismiss it.</strong> You can do this for as many as you like.</li>
            <li><strong>Confirm the outcome.</strong> You get a letter to the contractor that you can edit and print. Nothing is sent.</li>
          </ol>
        </section>
        <section>
          <h2>How good is it?</h2>
          {bench && <p>On a public test of {bench.cases} submittals, it let {bench.false_approvals} of {bench.bad_products} bad products through and chose the right outcome {Math.round((bench.outcome_accuracy ?? 0) * 100)}% of the time.</p>}
          <p>It is too strict with good products, so it is a first reader and not a judge. See <a href={href("evals")}>all the scores</a> or <a href={`${REPO}/blob/main/docs/FAILURES.md`}>what it still gets wrong</a>.</p>
        </section>
      </div>

      <p className="muted small start-foot"><span className="start-reset">Your decisions stay in this browser. <button className="link" onClick={startOver}>Start over</button> to clear them. </span>To check your own documents, <a href={`${REPO}#try-it`}>run the app on your computer</a>.</p>
    </>
  );
}

function Submittals({ project, reviews }: Building) {
  return (
    <div className="building">
      <h3>{project.name}</h3>
      {ABOUT[project.id] && <p className="muted">{ABOUT[project.id]}</p>}
      <ul className="plain tries">
        {reviews.map((r) => {
          const outcome = r.verdict?.outcome ?? r.draft?.outcome;
          return (
            <li key={r.id}>
              <a href={href("reviews", r.id)}>
                <strong>{[r.product?.manufacturer, r.product?.product].filter(Boolean).join(" ")}</strong>
                <span className="muted small">{r.product?.document_name}</span>
              </a>
              <span>{found(r)}</span>
              {outcome && (
                <span>
                  <span className={`try-outcome ${outcome}`}>{r.verdict ? `You decided: ${OUTCOME_LABEL[outcome].toLowerCase()}` : OUTCOME_LABEL[outcome]}</span>
                  <span className="muted small">{OUTCOME_MEANS[outcome]}</span>
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Example({ review, finding, marks }: NonNullable<Loaded["example"]>) {
  const outcome: Outcome | undefined = review.draft?.outcome;
  return (
    <section className="example" aria-label="One check, as an example">
      <div className="example-pages">
        <figure>
          <figcaption>The spec asks for</figcaption>
          <Clip url={fileUrl(review.id, "spec")} mark={marks.find((m) => m.doc === "spec")} />
        </figure>
        <figure>
          <figcaption>The data sheet says</figcaption>
          <Clip url={fileUrl(review.id, "submittal")} mark={marks.find((m) => m.doc === "submittal")} />
        </figure>
      </div>
      <div className="example-verdict">
        <div>
          <StatusBadge status={finding.status} />
          <p>{finding.reason}</p>
        </div>
        {outcome && <OutcomeStamp outcome={outcome} decided={false} />}
        <a className="btn primary big" href={href("reviews", review.id)}>Open this review</a>
      </div>
    </section>
  );
}

const HEIGHT = 168;

/** A window onto the real page, moved to the quoted words. */
function Clip({ url, mark }: { url: string; mark: Highlight | undefined }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [broken, setBroken] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    let live = true;
    loadPdf(url).then((d) => { if (live) setPdf(d); }, () => { if (live) setBroken(true); });
    return () => { live = false; };
  }, [url]);

  const first = mark?.boxes[0];
  const page = Math.max(620, width * 1.25);
  const tall = page * (11 / 8.5);
  const left = first ? Math.min(Math.max(0, first[0] * page - 64), Math.max(0, page - width)) : 0;
  const top = first ? Math.max(0, first[1] * tall - HEIGHT * 0.55) : 0;
  return (
    <div className="clip" ref={box} style={{ height: HEIGHT }}>
      <p className="sr-only">{mark?.quote}</p>
      {broken && <p className="pad">&ldquo;{mark?.quote}&rdquo;</p>}
      {!broken && pdf && mark && width > 0 && (
        <div aria-hidden="true" style={{ transform: `translate(${-left}px, ${-top}px)` }}>
          <PdfPage doc={pdf} pageNumber={mark.page} width={Math.floor(page)} onError={() => setBroken(true)}>
            {mark.boxes.map((b, i) => <div key={i} className="hl" style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }} />)}
          </PdfPage>
        </div>
      )}
    </div>
  );
}
