import { beforeEach, describe, expect, it } from "vitest";
import examples from "../../../tests/fixtures/letters.json";
import type { Finding, Project, Review, Verdict } from "../api";
import { draftLetter } from "./letter";
import { demoServer, type DemoData } from "./server";

describe("the letter in the demo", () => {
  for (const e of examples) {
    it(`says the same as the server's: ${e.name}`, () => {
      expect(draftLetter(e.about, e.findings as unknown as Finding[], e.verdict as Verdict)).toBe(e.letter);
    });
  }
});

const summary = { id: "review-1", title: "Fennmark Terrain 55", section: "09 65 19 TILE", created_at: "2026-12-26", status: "waiting", outcome: "rejected" };
const data = {
  projects: [{ id: "library", name: "Library", reviews: [summary, { ...summary, id: "review-2" }] }],
  reviews: { "review-1": { id: "review-1", status: "waiting", verdict: null, project: { id: "library", name: "Library" }, findings: examples[0]!.findings } },
  highlights: { "review-1": { a: [{ doc: "spec", page: 1, quote: "q", boxes: [] }] } },
  pages: { spec: { "1": "Static load limit: 250 psi. More words follow here." }, "review-1": { "1": "Wear layer 12 mil", "2": "Nothing" } },
  evals: [],
} as unknown as DemoData;

describe("the demo without a server", () => {
  let kept: Map<string, string>;
  let ask: ReturnType<typeof demoServer>;
  const store = () => ({ getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); } });
  const verdict: Verdict = { outcome: "revise_and_resubmit", reviewer: "Ana", actions: [] };
  const decide = () => ask("/reviews/review-1/decision", { method: "POST", body: JSON.stringify(verdict) });
  beforeEach(() => { kept = new Map(); ask = demoServer(data, store(), () => new Date(2026, 11, 29)); });

  it("keeps a decision in the browser and shows it everywhere", () => {
    decide();
    ask = demoServer(data, store(), () => new Date(2027, 0, 1)); // the page was loaded again
    expect((ask("/reviews/review-1") as Review).verdict).toMatchObject({ outcome: "revise_and_resubmit", reviewer: "Ana" });
    const [p] = ask("/projects") as Project[];
    expect(p!.reviews.map((r) => [r.status, r.outcome])).toEqual([["decided", "revise_and_resubmit"], ["waiting", "rejected"]]);
    const { markdown } = ask("/reviews/review-1/letter") as { markdown: string };
    expect(markdown).toContain("**Date:** December 29, 2026");
    expect(markdown).toContain("Reviewed by Ana");
  });
  it("saves an edited letter", () => {
    decide();
    ask("/reviews/review-1/letter", { method: "PUT", body: JSON.stringify({ markdown: "Mine" }) });
    expect(ask("/reviews/review-1/letter")).toEqual({ markdown: "Mine" });
  });
  it("refuses a second decision and a letter before the first", () => {
    expect(() => ask("/reviews/review-1/letter")).toThrow("no letter");
    decide();
    expect(decide).toThrow("not waiting");
  });
  it("finds words on the pages of the right document", () => {
    expect(ask("/reviews/review-1/search?doc=spec&q=LOAD%20static")).toEqual([{ page: 1, snippet: "Static load limit: 250 psi. More words follow here." }]);
    expect(ask("/reviews/review-1/search?doc=submittal&q=wear")).toMatchObject([{ page: 1 }]);
    expect(ask("/reviews/review-1/search?doc=submittal&q=static")).toEqual([]);
  });
  it("says plainly what it cannot do", () => {
    expect(() => ask("/projects", { method: "POST" })).toThrow("recorded demo");
    expect(() => ask("/reviews/nope")).toThrow("not found");
    expect(() => ask("/reviews/constructor")).toThrow("not found");
  });
});
