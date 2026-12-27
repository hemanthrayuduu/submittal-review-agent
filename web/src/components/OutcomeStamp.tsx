import type { Outcome } from "../api";
import { OUTCOME_LABEL } from "../logic/decision";

/** Dashed and marked "Draft" until a person decides, solid and marked "Decided" after. */
export function OutcomeStamp({ outcome, decided }: { outcome: Outcome; decided: boolean }) {
  return (
    <span className={`stamp ${outcome} ${decided ? "decided" : ""}`}>
      <small>{decided ? "Decided" : "Draft"}</small>
      {OUTCOME_LABEL[outcome]}
    </span>
  );
}
