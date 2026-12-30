import { describe, expect, it } from "vitest";

// Keeps the styles on the scale in docs/DESIGN.md. A new size needs a reason there first.
const sheets = Object.entries(import.meta.glob("../**/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>)
  .map(([file, css]) => [file, css.replace(/\/\*[\s\S]*?\*\//g, "")] as const);
const SPACE = [2, 4, 8, 12, 16, 24, 32, 48, 64];

describe.each(sheets)("%s", (_, css) => {
  const all = (pattern: RegExp) => [...css.matchAll(pattern)].map((m) => m[1]!.trim());
  it("uses the type sizes", () => {
    const sizes = [...all(/font-size:\s*([^;}]+)/g), ...all(/[\s;{]font:\s*([^;}]+)/g)];
    expect(sizes.filter((s) => s !== "inherit" && !s.includes("var(--t-") && !/^[\d.]+em$/.test(s))).toEqual([]);
  });
  it("uses the spacing scale", () => {
    const used = all(/(?:padding|margin|gap)[a-z-]*:\s*([^;}]+)/g).flatMap((v) => [...v.matchAll(/(\d+)px/g)].map((m) => Number(m[1])));
    expect(used.filter((n) => n !== 1 && !SPACE.includes(n))).toEqual([]);
  });
  it("changes layout at three widths only", () => {
    expect(all(/max-width:\s*(\d+)px\)/g).filter((w) => !["640", "900", "1200"].includes(w))).toEqual([]);
  });
});
