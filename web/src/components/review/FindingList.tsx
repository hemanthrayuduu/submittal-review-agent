import { useRef, type KeyboardEvent } from "react";
import type { Action, Finding } from "../../api";
import { GROUP_LABEL, GROUP_ORDER, type Group } from "../../logic/findings";
import { StatusBadge } from "../StatusBadge";

export function actionMark(a: Action | undefined): string {
  if (!a) return "";
  if (a.action === "agree") return "Agreed";
  if (a.action === "dismiss") return "Dismissed";
  return "Edited";
}

export function FindingList({ groups, tab, onTab, selected, onSelect, actions }: {
  groups: Record<Group, Finding[]>;
  tab: Group;
  onTab: (g: Group) => void;
  selected: string | null;
  onSelect: (id: string) => void;
  actions: Record<string, Action>;
}) {
  const tabs = useRef<Record<string, HTMLButtonElement | null>>({});
  const onTabKey = (e: KeyboardEvent, i: number) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const g = GROUP_ORDER[(i + d + GROUP_ORDER.length) % GROUP_ORDER.length]!;
    onTab(g);
    tabs.current[g]?.focus();
    e.preventDefault();
  };
  const list = groups[tab];
  return (
    <div className="finding-list">
      <div role="tablist" aria-label="Findings by result" className="tabs">
        {GROUP_ORDER.map((g, i) => (
          <button
            key={g} id={`tab-${g}`} role="tab" aria-selected={tab === g} aria-controls="finding-panel"
            tabIndex={tab === g ? 0 : -1} ref={(el) => { tabs.current[g] = el; }}
            className={`tab ${g}`} onClick={() => onTab(g)} onKeyDown={(e) => onTabKey(e, i)}
          >
            {GROUP_LABEL[g]} ({groups[g].length})
          </button>
        ))}
      </div>
      <div id="finding-panel" role="tabpanel" aria-labelledby={`tab-${tab}`}>
      <ul className="plain cards">
        {list.length === 0 && <li className="muted pad">Nothing here.</li>}
        {list.map((f) => {
          const a = actions[f.requirement_id];
          return (
            <li key={f.requirement_id}>
              <button className="card" aria-current={selected === f.requirement_id ? "true" : undefined} onClick={() => onSelect(f.requirement_id)}>
                <span className="clause">{f.clause}</span>
                <span className="card-name">{f.name}</span>
                <span className="card-meta">
                  <StatusBadge status={f.status} />
                  {f.flagged && <span className="chip flag">Look harder</span>}
                  {f.critical && <span className="chip">Holds up approval</span>}
                  {a && <span className="chip done">{actionMark(a)}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      </div>
    </div>
  );
}
