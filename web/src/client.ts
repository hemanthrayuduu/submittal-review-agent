// Fetch helpers for the routes in api.ts. Every failure becomes an ApiError whose message is safe to show.
import type {
  EvalRun, Highlight, Hit, Project, Review, Section, Verdict, Doc,
} from "./api";

/** The build for the demo site. It has no server and answers from a recording. See docs/DEMO.md. */
export const DEMO = import.meta.env.MODE === "demo";

/** What the first screen is called in links back to it. */
export const HOME = DEMO ? "Start" : "Projects";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Server errors are { detail: string }. Validation errors can carry a list, so anything else gets a plain fallback. */
export function detailOf(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string" && d.trim()) return d;
  }
  if (status === 404) return "That was not found.";
  if (status === 0) return "Could not reach the server. Check that it is running.";
  return `The server could not do that (error ${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (DEMO) return (await import("./demo/request")).demoRequest(path, init) as Promise<T>;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(detailOf(null, 0), 0);
  }
  const text = await res.text();
  let body: unknown = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = null; }
  if (!res.ok) throw new ApiError(detailOf(body, res.status), res.status);
  return body as T;
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

export const getProjects = () => request<Project[]>("/projects");
export const getProject = (id: string) => request<Project>(`/projects/${encodeURIComponent(id)}`);
export const deleteProject = (id: string) => request<{ status: string }>(`/projects/${encodeURIComponent(id)}`, { method: "DELETE" });
export const getSections = (id: string) => request<Section[]>(`/projects/${encodeURIComponent(id)}/sections`);
export const createProject = (form: FormData) => request<Project>("/projects", { method: "POST", body: form });
export const createReview = (projectId: string, form: FormData) =>
  request<{ id: string }>(`/projects/${encodeURIComponent(projectId)}/reviews`, { method: "POST", body: form });
export const getReview = (id: string) => request<Review>(`/reviews/${encodeURIComponent(id)}`);
export const stopReview = (id: string) => request<{ status: string }>(`/reviews/${encodeURIComponent(id)}/stop`, { method: "POST" });
export const resumeReview = (id: string) => request<{ status: string }>(`/reviews/${encodeURIComponent(id)}/resume`, { method: "POST" });
export const sendDecision = (id: string, verdict: Verdict) =>
  request<{ status: string }>(`/reviews/${encodeURIComponent(id)}/decision`, json("POST", verdict));
export const getHighlights = (id: string, requirementId: string) =>
  request<Highlight[]>(`/reviews/${encodeURIComponent(id)}/highlights/${encodeURIComponent(requirementId)}`);
export const searchDoc = (id: string, doc: Doc, q: string) =>
  request<Hit[]>(`/reviews/${encodeURIComponent(id)}/search?doc=${doc}&q=${encodeURIComponent(q)}`);
export const getLetter = (id: string) => request<{ markdown: string }>(`/reviews/${encodeURIComponent(id)}/letter`);
export const saveLetter = (id: string, markdown: string) =>
  request<{ markdown: string }>(`/reviews/${encodeURIComponent(id)}/letter`, json("PUT", { markdown }));
export const getEvals = () => request<EvalRun[]>("/evals");

export const fileUrl = (id: string, doc: Doc) => DEMO ? `/demo/${encodeURIComponent(id)}${doc === "submittal" ? "" : `-${doc}`}.pdf` : `/api/reviews/${encodeURIComponent(id)}/files/${doc}.pdf`;
export const letterPdfUrl = (id: string) => `/api/reviews/${encodeURIComponent(id)}/letter.pdf`;
export const eventsUrl = (id: string, after: number) => `/api/reviews/${encodeURIComponent(id)}/events?after=${after}`;
