import { ApiError } from "../client";
import { DEMO_KEY, DemoError, demoServer, type DemoData } from "./server";

let server: Promise<ReturnType<typeof demoServer>> | undefined;

async function load() {
  const res = await fetch("/demo/demo.json");
  if (!res.ok) throw new Error();
  return demoServer(await res.json() as DemoData, {
    getItem: (key) => localStorage.getItem(key), setItem: (key, value) => localStorage.setItem(key, value),
  });
}

export async function demoRequest(path: string, init?: RequestInit): Promise<unknown> {
  server ??= load();
  let answer;
  try { answer = await server; } catch {
    server = undefined; // so that "Try again" can work
    throw new ApiError("Could not load the recorded reviews. Check your connection and try again.", 0);
  }
  try { return answer(path, init); } catch (e) {
    if (e instanceof DemoError) throw new ApiError(e.message, e.status);
    throw e;
  }
}

/** Forgets every decision and letter kept in this browser. */
export function startOver() {
  try {
    for (const key of Object.keys(localStorage)) if (key.startsWith(DEMO_KEY) || key.startsWith("letter-draft:")) localStorage.removeItem(key);
  } catch { /* storage is off, so nothing was kept */ }
  window.location.hash = "#/";
  window.location.reload();
}
