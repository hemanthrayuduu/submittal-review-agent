import type { EvalRun, Outcome, Scorecard } from "../api";
import { OUTCOME_LABEL } from "./decision";

export type NumKey =
  | "false_approval_rate" | "outcome_accuracy" | "official_score" | "finding_precision" | "finding_recall" | "cost_per_review" | "seconds_per_review";

export interface Spread { min: number; max: number; measured: number; total: number }

/** Min and max over the repeats that measured this number. null when there are no repeats or none measured it. */
export function spreadOf(run: EvalRun, key: NumKey): Spread | null {
  if (run.repeats.length < 2) return null;
  const vals = run.repeats.map((r) => r[key]).filter((v): v is number => v !== null);
  if (vals.length === 0) return null;
  return { min: Math.min(...vals), max: Math.max(...vals), measured: vals.length, total: run.repeats.length };
}

/** null means not measured. It is never turned into 0. */
export const valueOf = (c: Scorecard, key: NumKey): number | null => c[key];

/** Runs grouped by the set they were scored on, in a fixed order, newest first inside a set. */
export function bySet(runs: EvalRun[]): { set: EvalRun["set"]; runs: EvalRun[] }[] {
  const order: EvalRun["set"][] = ["gate", "benchmark", "practice"];
  return order
    .map((set) => ({ set, runs: runs.filter((r) => r.set === set).sort((a, b) => b.written.localeCompare(a.written)) }))
    .filter((g) => g.runs.length > 0);
}

/** A missed case as the scorer writes it ("id: expected x, got y"), with the outcomes in plain words. */
export function missedText(line: string): string {
  const plain = (code: string) => (code === "None" ? "no result" : (OUTCOME_LABEL[code as Outcome] ?? code).toLowerCase());
  return line.replace(/: expected (\w+), got (\w+)$/, (_, wanted: string, got: string) => `: expected ${plain(wanted)}, got ${plain(got)}`);
}
