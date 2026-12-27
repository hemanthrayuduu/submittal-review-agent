import type { Finding, Status } from "../api";

export type Group = "not_met" | "cannot_verify" | "met";
export const GROUP_ORDER: Group[] = ["not_met", "cannot_verify", "met"];
export const GROUP_LABEL: Record<Group, string> = {
  not_met: "Not met",
  cannot_verify: "Can\u2019t verify",
  met: "Met",
};

export function groupOf(status: Status): Group {
  if (status === "NOT_MET") return "not_met";
  if (status === "CANNOT_VERIFY") return "cannot_verify";
  return "met"; // MET and MET_WITH_NOTE
}

/** "2.03.A.1" sorts as 2, 3, A, 1, so 2.03.A.2 comes before 2.03.A.10. */
export function compareClauses(a: string, b: string): number {
  const pa = a.split(/[.\s]+/);
  const pb = b.split(/[.\s]+/);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const x = pa[i];
    const y = pb[i];
    if (x === undefined) return -1;
    if (y === undefined) return 1;
    const nx = /^\d+$/.test(x);
    const ny = /^\d+$/.test(y);
    if (nx && ny) {
      const d = Number(x) - Number(y);
      if (d !== 0) return d;
    } else if (nx !== ny) {
      return nx ? -1 : 1;
    } else {
      const d = x.localeCompare(y);
      if (d !== 0) return d;
    }
  }
  return 0;
}

/** Inside a group: flagged first, then critical can't-verifies, then spec order. */
export function compareFindings(a: Finding, b: Finding): number {
  const fa = a.flagged ? 0 : 1;
  const fb = b.flagged ? 0 : 1;
  if (fa !== fb) return fa - fb;
  const ca = a.critical ? 0 : 1;
  const cb = b.critical ? 0 : 1;
  if (ca !== cb) return ca - cb;
  return compareClauses(a.clause, b.clause);
}

export function groupFindings(findings: Finding[]): Record<Group, Finding[]> {
  const out: Record<Group, Finding[]> = { not_met: [], cannot_verify: [], met: [] };
  for (const f of findings) out[groupOf(f.status)].push(f);
  for (const g of GROUP_ORDER) out[g].sort(compareFindings);
  return out;
}

/** The list a reviewer walks with j and k: not met, then can't verify, then met. */
export function walkOrder(groups: Record<Group, Finding[]>): Finding[] {
  return GROUP_ORDER.flatMap((g) => groups[g]);
}

/** The tab to open first: the first group that has anything in it. */
export function firstGroup(groups: Record<Group, Finding[]>): Group {
  return GROUP_ORDER.find((g) => groups[g].length > 0) ?? "not_met";
}

export const STATUS_LABEL: Record<Status, string> = {
  MET: "Met",
  MET_WITH_NOTE: "Met, with a note",
  NOT_MET: "Not met",
  CANNOT_VERIFY: "Can\u2019t verify",
};
