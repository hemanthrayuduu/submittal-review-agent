import type { ReactNode } from "react";
import { DEMO, HOME } from "../client";
import { DemoBar } from "../demo/DemoBar";
import { href } from "../router";

export function Shell({ route, children }: { route: string[]; children: ReactNode }) {
  const area = route[0] === "evals" ? "evals" : "projects";
  return (
    <>
      <header className="topbar">
        <a className="brand" href={href()}>Submittal review</a>
        <nav aria-label="Main">
          <a href={href()} aria-current={area === "projects" ? "page" : undefined}>{HOME}</a>
          <a href={href("evals")} aria-current={area === "evals" ? "page" : undefined}>Scores</a>
        </nav>
        <span className="spacer" />
        {DEMO ? <DemoBar /> : <span className="promise">Everything here is a draft until a person approves it. Nothing is sent.</span>}
      </header>
      <main id="main">{children}</main>
    </>
  );
}
