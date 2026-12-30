import { Fragment } from "react";
import type { EvalRun, Scorecard } from "../api";
import { getEvals } from "../client";
import { Meter } from "../components/Meter";
import { Empty, ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { bySet, missedText, spreadOf, type NumKey } from "../logic/evals";
import { duration, formatDay, money, percent, plural } from "../logic/format";

const SET_LABEL = { gate: "Made-up projects", benchmark: "Public benchmark", practice: "Practice cases" } as const;
const SET_ABOUT = {
  gate: "Small and easy. Every change to the tool must still pass them.",
  benchmark: "AEC-Bench: 36 submittals the tool was never tuned on. The fairest test here.",
  practice: "Public project manuals and data sheets, used to improve the tool.",
} as const;
const SETUP_LABEL: Record<string, string> = {
  graph: "One requirement at a time",
  "graph-small-checker": "One requirement at a time, with a smaller model",
  "graph-no-critic": "One requirement at a time, without the second look",
  "graph-drawings": "One requirement at a time, and reads the drawings",
  single: "One AI agent does it all",
};

type Fmt = (n: number) => string;
const decimal: Fmt = (n) => n.toFixed(2);

function Cell({ run, k, fmt, meter, basis }: { run: EvalRun; k: NumKey; fmt: Fmt; meter: boolean; basis: string }) {
  const v = run.overall[k];
  const sp = spreadOf(run, k);
  return (
    <td className="num-cell">
      {v === null ? (
        <span className="not-measured">Not measured</span>
      ) : (
        <>
          <span className="big-num">{fmt(v)}</span>
          {meter && <Meter value={v} min={sp?.min} max={sp?.max} />}
        </>
      )}
      <span className="basis">{basis}</span>
      {sp && (
        <span className="basis">
          {sp.min === sp.max ? `${run.repeats.length} repeats, all ${fmt(sp.min)}` : `${run.repeats.length} repeats: ${fmt(sp.min)} to ${fmt(sp.max)}`}
          {sp.measured < sp.total ? ` (${sp.measured} of ${sp.total} measured)` : ""}
        </span>
      )}
      {v === null && run.repeats.length > 1 && !sp && <span className="basis">No repeat measured it</span>}
    </td>
  );
}

function farBasis(c: Scorecard): string {
  return c.bad_products > 0 ? `${c.false_approvals} of ${plural(c.bad_products, "bad product")}` : "No bad products in this set";
}

export function EvalsScreen() {
  const { value, reload } = useAsync(getEvals, "evals");
  return (
    <div className="page wide">
      <div className="page-head">
        <div>
          <h1>Scores</h1>
          <p className="muted measure">How often the tool was right, on submittals where the right answer is known. The first number matters most: a bad product that gets approved can end up in the building.</p>
        </div>
      </div>
      {value.state === "loading" && <Loading what="Loading scores" />}
      {value.state === "error" && <ErrorBox title="Could not load scores" message={value.message} onRetry={reload} />}
      {value.state === "ready" && value.data.length === 0 && <Empty title="No scored runs yet"><p>Scores appear here after a run is scored against a set of known cases.</p></Empty>}
      {value.state === "ready" && value.data.length > 0 && (
        <>
          <div className="panel table-scroll" tabIndex={0} role="region" aria-label="Scores table">
            <table className="evals">
              <caption className="sr-only">Scores by run. Each number says how many cases it rests on. Not measured is shown in words, never as zero.</caption>
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Bad products approved<span className="dir">Should have been stopped, but got through. Lower is better.</span></th>
                  <th scope="col">Right outcome<span className="dir">The final answer was the right one.</span></th>
                  <th scope="col">Benchmark&rsquo;s own score<span className="dir">From 0 to 1, by the benchmark&rsquo;s script.</span></th>
                  <th scope="col">Flags that were right<span className="dir">Of the problems it raised, those on the answer list (precision).</span></th>
                  <th scope="col">Problems found<span className="dir">Of the problems on the answer list, those it raised (recall).</span></th>
                  <th scope="col">Cost per review</th>
                  <th scope="col">Time per review</th>
                </tr>
              </thead>
              <tbody>
                {bySet(value.data).map((g) => (
                  <Fragment key={g.set}>
                    <tr className="set-row"><th colSpan={8} scope="colgroup">{SET_LABEL[g.set]}. <span>{SET_ABOUT[g.set]}</span></th></tr>
                    {g.runs.map((r, i) => {
                      const n = plural(r.overall.cases, "case");
                      return (
                        <tr key={`${r.name}-${i}`}>
                          <th scope="row" className="run-name">
                            <span>{r.name}</span>
                            <span className="basis">{SETUP_LABEL[r.setup] ?? r.setup}</span>
                            <span className="basis">{formatDay(r.written)}. {n}{r.overall.errors ? `, ${plural(r.overall.errors, "error")}` : ""}</span>
                          </th>
                          <Cell run={r} k="false_approval_rate" fmt={percent} meter basis={farBasis(r.overall)} />
                          <Cell run={r} k="outcome_accuracy" fmt={percent} meter basis={n} />
                          <Cell run={r} k="official_score" fmt={decimal} meter basis={n} />
                          <Cell run={r} k="finding_precision" fmt={percent} meter basis={n} />
                          <Cell run={r} k="finding_recall" fmt={percent} meter basis={n} />
                          <Cell run={r} k="cost_per_review" fmt={money} meter={false} basis={n} />
                          <Cell run={r} k="seconds_per_review" fmt={duration} meter={false} basis={n} />
                        </tr>
                      );
                    })}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">The dot is the overall number. A pale bar behind it is the spread across repeats. Bars run from 0 to 100%.</p>

          <h2 className="spaced">Missed cases</h2>
          <div className="stack">
            {bySet(value.data).flatMap((g) => g.runs).map((r, i) => (
              <section key={`${r.name}-${i}`} className="panel pad">
                <h3>{r.name} <span className="muted">({SET_LABEL[r.set].toLowerCase()}, {plural(r.overall.cases, "case")})</span></h3>
                {r.overall.missed.length === 0 ? <p className="muted">No missed cases.</p> : (
                  <>
                    <p className="small muted">{plural(r.overall.missed.length, "case")} missed</p>
                    <ul className="missed">{r.overall.missed.map((m, j) => <li key={j}>{missedText(m)}</li>)}</ul>
                  </>
                )}
              </section>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
