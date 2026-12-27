import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Action, Finding, Status } from "../../api";
import { EDIT_STATUSES, actionProblem } from "../../logic/decision";
import { STATUS_LABEL } from "../../logic/findings";

export type Mode = "edit" | "dismiss" | null;

export function describeAction(a: Action): string {
  if (a.action === "agree") return "You agreed with this finding.";
  if (a.action === "dismiss") return `You dismissed this finding. Reason: ${a.reason ?? ""}`;
  return `You changed this to ${a.status ? STATUS_LABEL[a.status].toLowerCase() : "another result"}. Reason: ${a.reason ?? ""}`;
}

export function ActionPanel({ finding, action, mode, setMode, onAgree, onSave, onUndo }: {
  finding: Finding;
  action: Action | undefined;
  mode: Mode;
  setMode: (m: Mode) => void;
  onAgree: () => void;
  onSave: (a: Action) => void;
  onUndo: () => void;
}) {
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState<Status>(finding.status === "MET" || finding.status === "MET_WITH_NOTE" ? "NOT_MET" : "MET");
  const [problem, setProblem] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!mode) return;
    setReason(action && action.action === mode ? action.reason ?? "" : "");
    if (mode === "edit" && action?.action === "edit" && action.status) setStatus(action.status);
    setProblem("");
    input.current?.focus();
  }, [mode]); // eslint-disable-line react-hooks/exhaustive-deps

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!mode) return;
    const a: Action = mode === "edit"
      ? { requirement_id: finding.requirement_id, action: "edit", status, reason }
      : { requirement_id: finding.requirement_id, action: "dismiss", reason };
    const p = actionProblem(a);
    if (p) { setProblem(p); input.current?.focus(); return; }
    onSave(a);
    setMode(null);
  }

  const options = EDIT_STATUSES.filter((s) => s !== finding.status);

  return (
    <div className="actions">
      {action && !mode && (
        <p className="decided-line" role="status">
          {describeAction(action)} <button className="btn small quiet" onClick={onUndo}>Undo</button>
        </p>
      )}
      <div className="row action-buttons">
        <button className="btn" onClick={onAgree} aria-pressed={action?.action === "agree"}>Agree <kbd>a</kbd></button>
        <button className="btn" onClick={() => setMode("edit")} aria-pressed={mode === "edit" || action?.action === "edit"}>Edit <kbd>e</kbd></button>
        <button className="btn" onClick={() => setMode("dismiss")} aria-pressed={mode === "dismiss" || action?.action === "dismiss"}>Dismiss <kbd>d</kbd></button>
      </div>
      {mode && (
        <form className="reason-form" onSubmit={submit} onKeyDown={(e) => { if (e.key === "Escape") { setMode(null); } }} noValidate>
          {mode === "edit" && (
            <label className="field">The result should be
              <select value={status} onChange={(e) => setStatus(e.target.value as Status)}>
                {options.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
              </select>
            </label>
          )}
          <label className="field">{mode === "edit" ? "Why are you changing it? One line, it goes in the record." : "Why are you dismissing it? One line, it goes in the record."}
            <input ref={input} type="text" value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} aria-invalid={problem ? true : undefined} />
          </label>
          {problem && <div className="field-error" role="alert">{problem}</div>}
          <div className="row">
            <button className="btn primary">{mode === "edit" ? "Save change" : "Dismiss finding"}</button>
            <button type="button" className="btn quiet" onClick={() => setMode(null)}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}
