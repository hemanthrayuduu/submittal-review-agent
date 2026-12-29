import type { EvalRun, Highlight, Hit, Project, Review, Verdict } from "../api";
import { draftLetter } from "./letter";

// Answers the routes in api.ts from a recording. What a visitor decides stays in their own browser.

export interface DemoData {
  projects: Project[];
  reviews: Record<string, Review>;
  highlights: Record<string, Record<string, Highlight[]>>;
  pages: Record<string, Record<string, string>>; // document ("review-1", "review-1-spec"), then page number
  evals: EvalRun[];
}
interface Kept { verdict: Verdict & { decided_at: string }; letter: string }
type Store = Pick<Storage, "getItem" | "setItem">;

export const DEMO_KEY = "demo-decision:";
const MOST_HITS = 8;

export class DemoError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}
const missing = () => new DemoError("That was not found.", 404);
const own = <T,>(from: Record<string, T>, key: string): T => {
  if (!Object.hasOwn(from, key)) throw missing();
  return from[key]!;
};

export function demoServer(data: DemoData, store: Store, now: () => Date = () => new Date()) {
  const kept = (id: string): Kept | null => {
    try { return JSON.parse(store.getItem(DEMO_KEY + id) ?? "null") as Kept | null; } catch { return null; }
  };
  const keep = (id: string, value: Kept) => {
    try { store.setItem(DEMO_KEY + id, JSON.stringify(value)); }
    catch { throw new DemoError("This browser does not let the demo keep your decision.", 409); }
  };

  const projects = (): Project[] => data.projects.map((p) => ({
    ...p,
    reviews: p.reviews.map((r) => {
      const k = kept(r.id);
      return k ? { ...r, status: "decided", outcome: k.verdict.outcome } : r;
    }),
  }));
  const review = (id: string): Review => {
    const r = own(data.reviews, id);
    const k = kept(id);
    return k ? { ...r, status: "decided", verdict: k.verdict } : r;
  };

  function decide(id: string, verdict: Verdict) {
    const r = review(id);
    if (r.status !== "waiting") throw new DemoError("This review is not waiting for a decision.", 409);
    const listed = data.projects.flatMap((p) => p.reviews).find((x) => x.id === id);
    const date = now().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
    const about = { project: r.project.name, section: listed?.section ?? "", product: listed?.title ?? "", date };
    keep(id, { verdict: { ...verdict, decided_at: now().toISOString() }, letter: draftLetter(about, r.findings, verdict) });
    return { status: "decided" };
  }

  function letter(id: string, changed?: string) {
    review(id);
    const k = kept(id);
    if (!k) throw new DemoError("There is no letter until a person has decided this review.", 409);
    if (changed !== undefined) keep(id, { ...k, letter: changed });
    return { markdown: changed ?? k.letter };
  }

  function search(id: string, doc: string, q: string): Hit[] {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const pages = Object.entries(own(data.pages, doc === "submittal" ? id : `${id}-${doc}`));
    return pages.flatMap(([page, text]) => {
      const low = text.toLowerCase();
      if (!words.length || !words.every((w) => low.includes(w))) return [];
      const from = Math.max(0, low.indexOf(words[0]!) - 60);
      return [{ page: Number(page), snippet: `${from ? "... " : ""}${text.slice(from, from + 200)}${from + 200 < text.length ? " ..." : ""}` }];
    }).slice(0, MOST_HITS);
  }

  return function answer(path: string, init?: RequestInit): unknown {
    const url = new URL(path, "http://demo");
    const [kind, id = "", part, last = ""] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);
    const method = init?.method ?? "GET";
    const body = () => JSON.parse(String(init?.body));
    if (method === "POST" && kind === "reviews" && part === "decision") return decide(id, body() as Verdict);
    if (method === "PUT" && kind === "reviews" && part === "letter") return letter(id, (body() as { markdown: string }).markdown);
    if (method !== "GET") throw new DemoError("This is a recorded demo, so it cannot read new files.", 409);
    if (kind === "evals") return data.evals;
    if (kind === "projects" && !id) return projects();
    if (kind === "projects" && !part) return projects().find((p) => p.id === id) ?? fail();
    if (kind === "reviews" && !part) return review(id);
    if (kind === "reviews" && part === "letter") return letter(id);
    if (kind === "reviews" && part === "highlights") return own(own(data.highlights, id), last);
    if (kind === "reviews" && part === "search") return search(id, url.searchParams.get("doc") ?? "", url.searchParams.get("q") ?? "");
    return fail();
  };
}

function fail(): never { throw missing(); }
